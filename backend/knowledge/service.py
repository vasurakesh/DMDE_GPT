"""Everything that changes libraries and documents."""

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from access.grants import describe, replace_grants
from access.models import AccessGrant
from audit.service import record
from core.exceptions import Conflict
from core.ids import uuid7
from projects.models import ProjectActivity, note_activity

from . import files, tasks
from .models import DOCUMENT, LIBRARY, Document, DocumentVersion, IngestionJob, KnowledgeLibrary

Level = AccessGrant.Level
Action = ProjectActivity.Action
PERSONAL_NAME = "My files"
EXTENSIONS = {
    *("pdf", "doc", "docx", "odt", "rtf", "ppt", "pptx", "odp", "xls", "xlsx", "ods"),
    *("txt", "log", "md", "markdown", "csv", "tsv", "html", "htm", "xhtml", "epub"),
    *("png", "jpg", "jpeg", "tif", "tiff"),
}


def has_level(user, target, level) -> bool:
    return type(target).objects.visible_to(user, level).filter(pk=target.pk).exists()


def require(user, target, level):
    """The person can see `target`, but may not be allowed to do this with it."""
    if not has_level(user, target, level):
        raise PermissionDenied("You do not have the rights to do this here.")


def personal_library(user) -> KnowledgeLibrary:
    try:
        return KnowledgeLibrary.objects.get_or_create(
            owner=user, is_personal=True, defaults={"name": PERSONAL_NAME}
        )[0]
    except IntegrityError:  # Two uploads at the same moment.
        return KnowledgeLibrary.objects.get(owner=user, is_personal=True)


def create_library(request, serializer) -> KnowledgeLibrary:
    """A library of one's own, or a notebook in a project that the person may add to."""
    project = serializer.validated_data.get("project")
    if project is not None:
        require(request.user, project, Level.EDIT)
    with transaction.atomic():
        library = serializer.save(owner=request.user)
        record("libraries.create", request=request, target=library, detail=_place(library))
        note_activity(library.project_id, request.user, Action.NOTEBOOK_ADDED, library.name)
    return library


def _place(library) -> dict:
    return {"project": str(library.project_id)} if library.project_id else {}


@transaction.atomic
def link_library(request, project, library):
    """Let answers in the project use a library. This opens it to nobody."""
    require(request.user, project, Level.EDIT)
    if library.is_personal or library.project_id:
        raise Conflict("Only a library that is not part of a project can be connected.")
    if not project.linked_libraries.filter(pk=library.pk).exists():
        project.linked_libraries.add(library)
        detail = {"library": str(library.pk), "name": library.name}
        record("projects.link_library", request=request, target=project, detail=detail)
        # Its name is not shown, because other members may not know that this library exists.
        note_activity(project.pk, request.user, Action.LIBRARY_LINKED)


@transaction.atomic
def unlink_library(request, project, library_id):
    require(request.user, project, Level.EDIT)
    library = get_object_or_404(project.linked_libraries, pk=library_id)
    project.linked_libraries.remove(library)
    detail = {"library": str(library.pk), "name": library.name}
    record("projects.unlink_library", request=request, target=project, detail=detail)
    note_activity(project.pk, request.user, Action.LIBRARY_UNLINKED)


# --- documents


def add_document(request, library, upload, tags=()) -> Document:
    require(request.user, library, Level.EDIT)
    _check_upload(upload)
    title = upload.name.rpartition(".")[0].strip()[:300] or upload.name[:300]
    document = Document(library=library, title=title, tags=list(tags), created_by=request.user)
    _store_version(request, document, upload, number=1)
    return document


def add_version(request, document, upload) -> DocumentVersion:
    require(request.user, document, Level.EDIT)
    _check_upload(upload)
    return _store_version(request, document, upload)


def _check_upload(upload):
    extension = upload.name.rpartition(".")[2].lower()
    if extension not in EXTENSIONS:
        raise ValidationError({"file": ["This type of file is not supported."]})
    if upload.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ValidationError({"file": [f"The limit is {settings.MAX_UPLOAD_MB} MB for a file."]})
    if upload.size == 0:
        raise ValidationError({"file": ["This file is empty."]})


def _store_version(request, document, upload, number=None) -> DocumentVersion:
    version = DocumentVersion(
        id=uuid7(), document=document, file_name=upload.name[-255:], created_by=request.user
    )
    version.file_path, version.size_bytes, version.sha256 = files.save_upload(upload, version.pk)
    try:
        with transaction.atomic():
            if number is None:
                Document.objects.select_for_update().get(pk=document.pk)
                newest = document.versions.order_by("-number").first()
                if newest and newest.sha256 == version.sha256:
                    raise Conflict("This file is the same as the newest version.")
                number = (document.versions.aggregate(top=Max("number"))["top"] or 0) + 1
            else:
                document.save()
            version.number = number
            version.save()
            job = IngestionJob.objects.create(version=version, heartbeat_at=timezone.now())
            record(
                "documents.upload",
                request=request,
                target=document,
                detail={"title": document.title, "version": number, "sha256": version.sha256},
            )
            note_activity(
                document.library.project_id,
                request.user,
                Action.FILE_ADDED if number == 1 else Action.FILE_UPDATED,
                "" if document.is_restricted else document.title,
            )
            transaction.on_commit(lambda: tasks.process.delay(str(job.pk)))
    except BaseException:
        files.original_path(version).unlink(missing_ok=True)
        raise
    return version


@transaction.atomic
def retry(request, version):
    require(request.user, version.document, Level.EDIT)
    job = IngestionJob.objects.select_for_update().get(version=version)
    if job.status != IngestionJob.Status.FAILED:
        raise Conflict("Only a failed document can be tried again.")
    if not files.original_path(version).is_file():
        raise Conflict("The file is gone. Upload it again.")
    job.status, job.error, job.attempts = IngestionJob.Status.QUEUED, "", 0
    job.heartbeat_at, job.finished_at = timezone.now(), None
    job.save()
    version.status = DocumentVersion.Status.QUEUED
    version.save(update_fields=["status", "updated_at"])
    record("documents.retry", request=request, target=version.document)
    transaction.on_commit(lambda: tasks.process.delay(str(job.pk)))


@transaction.atomic
def delete_document(request, document):
    require(request.user, document, Level.EDIT)
    document.deleted_at = timezone.now()
    document.save(update_fields=["deleted_at", "updated_at"])
    record("documents.delete", request=request, target=document, detail={"title": document.title})
    subject = "" if document.is_restricted else document.title
    note_activity(document.library.project_id, request.user, Action.FILE_DELETED, subject)
    transaction.on_commit(lambda: tasks.sync_document.delay(str(document.pk)))


@transaction.atomic
def delete_library(request, library):
    require(request.user, library, Level.MANAGE)
    if library.is_personal:
        raise Conflict("Your own files have to stay. Delete single documents instead.")
    library.deleted_at = timezone.now()
    library.save(update_fields=["deleted_at", "updated_at"])
    record("libraries.delete", request=request, target=library, detail={"name": library.name})
    note_activity(library.project_id, request.user, Action.NOTEBOOK_DELETED, library.name)
    transaction.on_commit(lambda: tasks.sync_library.delay(str(library.pk)))


# --- access


@transaction.atomic
def set_library_access(request, library, grants):
    require(request.user, library, Level.MANAGE)
    if library.is_personal:
        raise Conflict("Your own files cannot be shared. Put the document in another library.")
    if library.project_id:
        raise Conflict("A notebook is open to the members of its project. Change them there.")
    replace_grants(LIBRARY, library.pk, grants)
    _record_access("libraries.share", request, library, grants)
    transaction.on_commit(lambda: tasks.sync_library.delay(str(library.pk)))


@transaction.atomic
def set_document_access(request, document, is_restricted, grants):
    """Only managers of the library decide this. Editors could otherwise lock others out."""
    require(request.user, document.library, Level.MANAGE)
    document.is_restricted = is_restricted
    document.save(update_fields=["is_restricted", "updated_at"])
    replace_grants(DOCUMENT, document.pk, grants if is_restricted else [])
    _record_access("documents.share", request, document, grants, restricted=is_restricted)
    transaction.on_commit(lambda: tasks.sync_document.delay(str(document.pk)))


def _record_access(action, request, target, grants, **extra):
    detail = {"grants": describe(grants)} | extra
    record(action, request=request, target=target, detail=detail)


@transaction.atomic
def set_owner(request, library, owner):
    if library.is_personal:
        raise Conflict("A person's own files cannot be given to someone else.")
    if library.project_id:
        raise Conflict("A notebook belongs to its project. Change the owner of the project.")
    previous, library.owner = library.owner, owner
    library.save(update_fields=["owner", "updated_at"])
    record(
        "libraries.set_owner",
        request=request,
        target=library,
        detail={"from": previous.username, "to": owner.username},
    )
    transaction.on_commit(lambda: tasks.sync_library.delay(str(library.pk)))


@transaction.atomic
def set_imported(request, library, is_imported: bool):
    library.is_imported = is_imported
    library.save(update_fields=["is_imported", "updated_at"])
    detail = {"name": library.name, "is_imported": is_imported}
    record("libraries.set_imported", request=request, target=library, detail=detail)
