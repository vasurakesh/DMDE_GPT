"""The background steps that turn an uploaded file into something that can be searched.

Each step can be repeated without harm, and a job continues at the step where it stopped.
"""

import json
import threading
import time
from contextlib import contextmanager
from datetime import timedelta

import structlog
from django.db import connection, transaction
from django.utils import timezone

from core import valkey
from models_registry.models import RegisteredModel

from . import files, inference, parser_client, scanner
from .access_tags import document_acl
from .chunking import split
from .models import (
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    RetrievalSettings,
    VersionIndex,
)
from .vectors import Point, VectorStoreError, index_name, store

log = structlog.get_logger(__name__)

MAX_ATTEMPTS = 5
HEARTBEAT_SECONDS = 20
LOST_AFTER = timedelta(minutes=2)
Step, JobStatus, VersionStatus = IngestionJob.Step, IngestionJob.Status, DocumentVersion.Status


class Rejected(Exception):
    """This file will not be accepted, however often it is tried."""


class Waiting(Exception):
    """Something has to be set up first. This does not count as an attempt."""


TEMPORARY = (
    inference.InferenceError,
    VectorStoreError,
    parser_client.ParserUnavailable,
    scanner.ScannerError,
)


def run(job_id) -> int | None:
    """Do the remaining steps of a job. Gives the seconds to wait before another attempt."""
    job = _claim(job_id)
    if job is None:
        return None
    steps = {Step.CHECK: _check, Step.READ: _read, Step.SPLIT: _split, Step.INDEX: _index}
    order = list(steps)
    try:
        with _heartbeat(job):
            for step in order[order.index(job.step) :]:
                _update(job, step=step, progress=0)
                steps[step](job)
        _update(job, status=JobStatus.DONE, error="", progress=100, finished_at=timezone.now())
        return None
    except (Rejected, parser_client.ParseFailed) as error:
        _fail(job, str(error))
    except Waiting as error:
        _update(
            job,
            status=JobStatus.QUEUED,
            attempts=job.attempts - 1,
            error=str(error),
            heartbeat_at=timezone.now(),
        )
        return 60
    except TEMPORARY as error:
        log.warning("ingestion_interrupted", job=str(job.pk), step=job.step, error=str(error))
        text = str(error) if not isinstance(error, VectorStoreError) else "The index is not ready."
        if job.attempts < MAX_ATTEMPTS:
            _update(job, status=JobStatus.QUEUED, error=text[:300], heartbeat_at=timezone.now())
            return 15 * 2**job.attempts
        _fail(job, text)
    except Exception:
        log.exception("ingestion_failed", job=str(job.pk), step=job.step)
        _fail(job, "Something went wrong while reading this file.")
    return None


def _claim(job_id) -> IngestionJob | None:
    with transaction.atomic():
        job = (
            IngestionJob.objects.select_for_update()
            .filter(pk=job_id, status__in=IngestionJob.ACTIVE)
            .first()
        )
        if job is None:
            return None
        alive = job.heartbeat_at and job.heartbeat_at > timezone.now() - LOST_AFTER
        if job.status == JobStatus.RUNNING and alive:
            return None  # Another worker has it.
        if not Document.objects.live().filter(pk=job.version.document_id).exists():
            _update(job, status=JobStatus.FAILED, error="The document was deleted.")
            return None
        job.attempts += 1
        now = timezone.now()
        _update(
            job,
            status=JobStatus.RUNNING,
            attempts=job.attempts,
            heartbeat_at=now,
            started_at=job.started_at or now,
        )
        _set_status(job.version, VersionStatus.PROCESSING)
    return job


def _update(job, **values):
    for name, value in values.items():
        setattr(job, name, value)
    IngestionJob.objects.filter(pk=job.pk).update(**values)


def _set_status(version, status):
    version.status = status
    version.save(update_fields=["status", "updated_at"])


def _fail(job, text):
    _update(job, status=JobStatus.FAILED, error=text[:300], finished_at=timezone.now())
    # A version that worked before a failed re-index keeps working.
    if not job.version.indexes.exists():
        _set_status(job.version, VersionStatus.FAILED)


@contextmanager
def _heartbeat(job):
    stop = threading.Event()

    def beat():
        try:
            while not stop.wait(HEARTBEAT_SECONDS):
                IngestionJob.objects.filter(pk=job.pk).update(heartbeat_at=timezone.now())
        finally:
            connection.close()

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


# --- steps


def _check(job):
    from django.conf import settings

    path = files.original_path(job.version)
    if not path.is_file():
        raise Rejected("The uploaded file is missing. Upload it again.")
    if settings.CLAMAV_HOST and (found := scanner.find_malware(path)):
        log.warning("malware_found", version=str(job.version_id), name=found)
        path.unlink()
        raise Rejected(f"The malware scanner refused this file: {found}.")


def _read(job):
    version = job.version
    extension = version.file_name.rpartition(".")[2].lower()
    parser_client.parse(files.original_path(version), extension, files.parsed_dir(version))
    parsed = load_parsed(version)
    metadata = parsed["metadata"]
    version.kind = metadata.pop("kind", "")
    version.page_count = len(parsed["pages"]) or None
    version.metadata = metadata
    version.save(update_fields=["kind", "page_count", "metadata", "updated_at"])


def load_parsed(version) -> dict:
    path = files.parsed_dir(version) / "document.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _split(job):
    options = RetrievalSettings.load()
    sections = split(
        load_parsed(job.version)["blocks"],
        part_tokens=options.part_tokens,
        section_tokens=max(options.section_tokens, options.part_tokens),
    )
    rows, position = [], 0
    for section in sections:
        shared = {"version": job.version, "heading_path": section.heading_path}
        parent = DocumentChunk(
            position=position, text=section.text, page=section.page, end=len(section.text), **shared
        )
        rows.append(parent)
        position += 1
        for part in section.parts:
            rows.append(DocumentChunk(parent=parent, position=position, **vars(part), **shared))
            position += 1
    with transaction.atomic():
        job.version.chunks.all().delete()
        VersionIndex.objects.filter(version=job.version).delete()
        DocumentChunk.objects.bulk_create(rows, batch_size=500)


def _index(job):
    model = inference.default_model(RegisteredModel.Role.EMBEDDING)
    if model is None:
        raise Waiting("Waiting for an embedding model. An administrator has to set one up.")
    options = RetrievalSettings.load()
    if options.search_model is None:
        options.search_model = model
        options.save(update_fields=["search_model"])
    targets = {model.pk: model}
    if options.search_model.is_active:
        # During a re-index, searches still use the old model, so both need the new document.
        targets[options.search_model_id] = options.search_model
    for target in targets.values():
        index_version(job.version, target, lambda percent: _update(job, progress=percent))
    _publish(job.version)


def index_version(version, model, report=lambda percent: None):
    """Compute the vectors of a version with one model and store them."""
    if VersionIndex.objects.filter(version=version, model=model).exists():
        return
    document = Document.objects.select_related("library__project").get(pk=version.document_id)
    acl, index = document_acl(document), index_name(model)
    parts = list(version.chunks.filter(parent__isnull=False).order_by("position"))
    for at in range(0, len(parts), inference.EMBED_BATCH):
        batch = parts[at : at + inference.EMBED_BATCH]
        texts = [_searchable(document, part) for part in batch]
        vectors = inference.embed(model, texts, user_id="ingestion", priority="batch")
        if at == 0:
            store().ensure(index, len(vectors[0]))
            store().remove(index, version=str(version.pk))
        payload = {
            "document": str(document.pk),
            "version": str(version.pk),
            "library": str(document.library_id),
            "acl": acl,
            "current": False,
        }
        points = [
            Point(str(part.pk), vector, payload | {"text": text})
            for part, text, vector in zip(batch, texts, vectors, strict=True)
        ]
        store().add(index, points)
        report(round(100 * (at + len(batch)) / len(parts)))
    VersionIndex.objects.create(version=version, model=model, vectors=len(parts))


def _searchable(document, part) -> str:
    """A passage makes more sense, to people and to models, under its title and headings."""
    return "\n".join([" > ".join([document.title, *part.heading_path]), part.text])


def _publish(version):
    with transaction.atomic():
        document = Document.objects.select_for_update().get(pk=version.document_id)
        _set_status(version, VersionStatus.READY)
        if document.current_version is None or document.current_version.number < version.number:
            document.current_version = version
            document.save(update_fields=["current_version", "updated_at"])
    sync_document(document.pk)


# --- keeping the index in step with the database


def used_models() -> list[RegisteredModel]:
    return list(
        RegisteredModel.objects.filter(
            pk__in=VersionIndex.objects.values("model"), role=RegisteredModel.Role.EMBEDDING
        )
    )


def sync_document(document_id):
    """Write the access list and the current version of a document to the index."""
    documents = Document.objects.select_related("library__project")
    document = documents.filter(pk=document_id).first()
    if document is None:
        return
    gone = not Document.objects.live().filter(pk=document_id).exists()
    for model in used_models():
        if gone:
            store().remove(index_name(model), document=str(document.pk))
        else:
            current = str(document.current_version_id) if document.current_version_id else None
            store().update_document(
                index_name(model), str(document.pk), document_acl(document), current
            )


def reindex(seconds: float) -> bool:
    """Move the library to the default embedding model, a while at a time. True when finished.

    Searches use the old index until the new one is complete.
    """
    options = RetrievalSettings.load()
    model = inference.default_model(RegisteredModel.Role.EMBEDDING)
    if model is None:
        return True
    lock = valkey.client().lock("knowledge:reindex", timeout=900, blocking_timeout=0)
    if not lock.acquire():
        return False
    try:
        end = time.monotonic() + seconds
        while version := _not_indexed(model):
            if time.monotonic() > end:
                return False
            index_version(version, model)
            sync_document(version.document_id)
            lock.reacquire()
        old, options.search_model = options.search_model, model
        options.save(update_fields=["search_model"])
        if old is not None and old != model:
            store().drop(index_name(old))
            VersionIndex.objects.filter(model=old).delete()
            log.info("reindex_finished", model=model.display_name)
        return True
    finally:
        if lock.owned():
            lock.release()


def missing_versions(model):
    """Versions that people can use but that this model has no vectors of."""
    current = Document.objects.live().values("current_version")
    return DocumentVersion.objects.filter(pk__in=current).exclude(indexes__model=model)


def _not_indexed(model) -> DocumentVersion | None:
    return missing_versions(model).order_by("created_at").first()


def requeue_lost() -> list:
    """Jobs whose worker or message was lost. Claiming a job twice is harmless."""
    now = timezone.now()
    lost = IngestionJob.objects.filter(status=JobStatus.RUNNING, heartbeat_at__lt=now - LOST_AFTER)
    waiting = IngestionJob.objects.filter(
        status=JobStatus.QUEUED, heartbeat_at__lt=now - timedelta(minutes=15)
    )
    ids = list((lost | waiting).values_list("pk", flat=True)[:500])
    IngestionJob.objects.filter(pk__in=ids).update(status=JobStatus.QUEUED, heartbeat_at=now)
    return ids
