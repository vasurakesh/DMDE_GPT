"""Queues the work of the studio, and does it in the studio worker."""

import io
import threading
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

import structlog
from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from access.models import AccessGrant
from audit.service import record
from chat.service import choose_model
from core.exceptions import Conflict
from knowledge import scanner
from knowledge.inference import InferenceError
from knowledge.parser_client import ParseFailed, ParserUnavailable
from knowledge.vectors import VectorStoreError
from projects.models import Project

from . import assist, converter, generate, material, parts, service, store
from .models import Artifact, ArtifactComment, ArtifactFile, ArtifactVersion, StudioJob
from .writer import Cancelled, Writer

log = structlog.get_logger(__name__)
Task, Status = StudioJob.Task, StudioJob.Status
Level = AccessGrant.Level
HEARTBEAT_SECONDS = 20
LOST_AFTER = timedelta(minutes=2)
# One person's long requests must not fill the queue for everyone.
MAX_ACTIVE = 5


class Refused(Exception):
    """Something changed since the request was made. The message is shown to the person."""


def queue(user, task: str, request: dict, artifact=None, pk=None) -> StudioJob:
    from .tasks import run

    if StudioJob.objects.filter(user=user, status__in=StudioJob.ACTIVE).count() >= MAX_ACTIVE:
        raise Conflict("Wait until one of your running requests is done, or cancel it.")
    job = StudioJob(user=user, task=task, request=request, artifact=artifact)
    if pk is not None:
        job.pk = pk
    job.save(force_insert=True)
    transaction.on_commit(lambda: run.delay(str(job.pk)))
    return job


def cancel(job) -> StudioJob:
    """At once for the person. The worker notices at its next step and stops."""
    active = StudioJob.objects.filter(pk=job.pk, status__in=StudioJob.ACTIVE)
    if active.update(status=Status.CANCELLED, finished_at=timezone.now(), partial=""):
        job.refresh_from_db()
    return job


# --- in the worker


def run(job_id):
    if not StudioJob.objects.filter(pk=job_id, status=Status.QUEUED).update(
        status=Status.RUNNING, heartbeat_at=timezone.now()
    ):
        return  # Cancelled, or taken by another worker.
    job = StudioJob.objects.select_related("user", "artifact").get(pk=job_id)
    steps = {
        Task.CREATE: _create,
        Task.ASSIST: _assist,
        Task.IMPORT: _import,
        Task.EXPORT: _export,
    }
    try:
        with _heartbeat(job):
            result = steps[job.task](job)
        _finish(job, status=Status.DONE, result=result)
    except Cancelled:
        log.info("studio_job_cancelled", job=str(job.pk))
    except (Refused, InferenceError, material.MaterialError, ParseFailed) as error:
        _finish(job, status=Status.FAILED, error=str(error)[:300])
    except ParserUnavailable:
        _finish(job, status=Status.FAILED, error="The file converter does not respond.")
    except scanner.ScannerError:
        _finish(job, status=Status.FAILED, error="The virus scanner does not respond.")
    except VectorStoreError:
        _finish(job, status=Status.FAILED, error="The document search does not respond.")
    except ValidationError as error:
        log.warning("studio_result_refused", job=str(job.pk), error=str(error)[:300])
        _finish(job, status=Status.FAILED, error="The result was not usable. Try again.")
    except Exception:
        log.exception("studio_job_failed", job=str(job.pk), task=job.task)
        _finish(job, status=Status.FAILED, error="Something went wrong. Try again.")
    finally:
        if job.task == Task.IMPORT:
            store.import_path(job.pk).unlink(missing_ok=True)


def _finish(job, **values):
    values |= {"finished_at": timezone.now(), "step": "", "partial": ""}
    StudioJob.objects.filter(pk=job.pk, status=Status.RUNNING).update(**values)


@contextmanager
def _heartbeat(job):
    stop = threading.Event()

    def beat():
        try:
            while not stop.wait(HEARTBEAT_SECONDS):
                StudioJob.objects.filter(pk=job.pk).update(heartbeat_at=timezone.now())
        finally:
            connection.close()

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


def fail_lost():
    """Work whose worker was stopped. The person starts it again, so nothing runs twice."""
    before = timezone.now() - LOST_AFTER
    StudioJob.objects.filter(status=Status.RUNNING, heartbeat_at__lt=before).update(
        status=Status.FAILED,
        error="This was interrupted. Try again.",
        finished_at=timezone.now(),
        partial="",
    )


def _project(job) -> Project | None:
    pk = job.request.get("project")
    if not pk:
        return None
    found = Project.objects.visible_to(job.user, Level.EDIT).filter(pk=pk).first()
    if found is None:
        raise Refused("You can no longer add something to this project.")
    return found


def _open(job, level) -> Artifact:
    """The artifact as it is now, if the person may still use it."""
    found = Artifact.objects.visible_to(job.user, level).filter(pk=job.artifact_id).first()
    if found is None or not job.user.is_active:
        raise Refused("You no longer have access to this.")
    return found


def _still_running(job):
    if not StudioJob.objects.filter(pk=job.pk, status=Status.RUNNING).exists():
        raise Cancelled


def _writer(job, project) -> Writer:
    try:
        return Writer(job, choose_model(job.request.get("model"), project))
    except ValidationError as error:
        raise Refused("The AI model is not available. Choose another.") from error


def _create(job) -> dict:
    project, asked = _project(job), job.request
    kind, prompt, options = asked["kind"], asked["prompt"], dict(asked["options"])
    writer = _writer(job, project)
    if sheet := options.pop("sheet", None):
        given = Artifact.objects.visible_to(job.user).filter(pk=sheet, kind="sheet").first()
        if given is None:
            raise Refused("You no longer have access to this spreadsheet.")
        columns, rows = material.table_of(given.content)
        options["table"] = {"name": given.title, "columns": columns, "rows": rows}
    if asked["sources"] is not None:
        writer.step("Reading the documents")
    found = material.gather(job.user, project, writer.model, asked["sources"], prompt, kind)
    title, content = generate.make(writer, kind, prompt, options, found)
    _still_running(job)
    made = service.create(
        job.user, kind=kind, title=title, content=content, project=project, by_ai=True
    )
    return {"artifact": str(made.pk)}


def _assist(job) -> dict:
    artifact, asked = _open(job, Level.EDIT), job.request
    writer = _writer(job, artifact.project)
    prompt = asked["instruction"] or asked["text"][:1000] or artifact.title
    if asked["sources"] is not None:
        writer.step("Reading the documents")
    found = material.gather(
        job.user, artifact.project, writer.model, asked["sources"], prompt, artifact.kind
    )
    return assist.run(writer, artifact, asked, found)


# --- files


def _import(job) -> dict:
    """Read a file into a new artifact, and keep the file itself beside it."""
    asked, project = job.request, _project(job)
    path = store.import_path(job.pk)
    if settings.CLAMAV_HOST and (found := scanner.find_malware(path)):
        raise Refused(f"This file contains malware: {found}")
    content, pictures = converter.load(path, asked["extension"])
    comments = content.pop("comments", [])
    known = {name: ArtifactFile().pk for name in pictures if store.image_type(pictures[name][:16])}
    content = _named(content, {name: str(pk) for name, pk in known.items()})
    _still_running(job)
    with transaction.atomic():
        made = service.create(
            job.user,
            kind=asked["kind"],
            title=Path(asked["name"]).stem or asked["name"],
            content=content,
            project=project,
            reason=ArtifactVersion.Reason.IMPORTED,
        )
        for name, pk in known.items():
            data = pictures[name]
            service.add_file(
                made, io.BytesIO(data), name=name, media_type=store.image_type(data[:16]), pk=pk
            )
        _add_comments(made, comments)
        with path.open("rb") as source:
            service.add_file(
                made,
                source,
                name=asked["name"],
                media_type="application/octet-stream",
                role=ArtifactFile.Role.ORIGINAL,
            )
    return {"artifact": str(made.pk)}


def _named(value, names: dict[str, str]):
    """Pictures come with names of their own, and get the ids under which they are stored."""
    if isinstance(value, list):
        return [_named(item, names) for item in value]
    if isinstance(value, dict):
        return {
            key: names.get(item) if key == "asset" else _named(item, names)
            for key, item in value.items()
        }
    return value


def _add_comments(artifact, comments: list[dict]):
    for thread in comments:
        parent = None
        for entry in thread["entries"]:
            text = str(entry.get("text") or "").strip()
            if not text:
                continue
            made = ArtifactComment.objects.create(
                artifact=artifact,
                anchor=None if parent else thread["anchor"],
                parent=parent,
                author_name=str(entry.get("author") or "Unknown")[:150],
                text=text[:4000],
            )
            parent = parent or made


def _export(job) -> dict:
    artifact, asked = _open(job, Level.VIEW), job.request
    target, kind, content = asked["format"], artifact.kind, dict(artifact.content)
    if asked.get("version"):
        version = artifact.versions.filter(number=asked["version"]).first()
        if version is None:
            raise Refused("This version no longer exists.")
        content = dict(version.content)
    if kind == Artifact.Kind.DASHBOARD:
        kind, content = "sheet", parts.dashboard_as_sheet(content, artifact.title)
    elif kind == Artifact.Kind.CARDS and target == "csv":
        lines = [["Front", "Back"], *([c["front"], c["back"]] for c in content["cards"])]
        kind, content = "sheet", parts.workbook([{"name": "Cards", "rows": lines}], formulas=False)
    elif kind in {Artifact.Kind.CARDS, Artifact.Kind.QUIZ}:
        text = parts.study_document(kind, content, artifact.title)
        kind, content = "document", converter.to_document(text)
    elif kind == Artifact.Kind.DOCUMENT:
        content["comments"] = _comments_of(artifact)
    content["author"] = artifact.owner.display_name
    converter.export(
        content,
        kind=kind,
        target=target,
        title=artifact.title,
        files=artifact.files.filter(role=ArtifactFile.Role.IMAGE),
        to=store.export_path(job.pk),
    )
    detail = {"kind": artifact.kind, "format": target}
    record("artifacts.export", actor=job.user, target=artifact, detail=detail)
    name = "".join(c if c.isalnum() or c in " -_.()" else "_" for c in artifact.title).strip()
    return {"file": f"{name or 'file'}.{target}"}


def _comments_of(artifact) -> list[dict]:
    roots = artifact.comments.filter(parent=None).exclude(anchor=None).prefetch_related("replies")
    return [
        {
            "anchor": str(root.anchor),
            "resolved": root.resolved_at is not None,
            "entries": [
                {"author": c.author_name, "text": c.text, "at": c.created_at.isoformat()}
                for c in [root, *root.replies.all()]
            ],
        }
        for root in roots
    ]


def purge(before, exports_before):
    """Erase what was deleted long ago, and files that belong to nothing any more."""
    Artifact.objects.filter(deleted_at__lt=before).delete()
    StudioJob.objects.filter(finished_at__lt=before).delete()
    kept = set(map(str, Artifact.objects.values_list("pk", flat=True)))
    # An import writes its files before its row can be seen, so young ones are left alone.
    for name in store.names_in("artifacts"):
        if name not in kept and _is_old(store.artifact_dir(name), exports_before):
            store.remove("artifacts", name)
    for folder in ("exports", "imports"):
        for name in store.names_in(folder):
            if _is_old(store.root() / folder / name, exports_before):
                store.remove(folder, name)


def _is_old(path: Path, before) -> bool:
    try:
        return path.stat().st_mtime < before.timestamp()
    except FileNotFoundError:
        return False
