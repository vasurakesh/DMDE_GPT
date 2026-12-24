"""Everything that changes an artifact."""

import json
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from access.models import AccessGrant
from audit.service import record
from core.exceptions import Conflict
from projects.models import Project, ProjectActivity, note_activity
from projects.service import require

from . import content as contents
from . import store
from .models import Artifact, ArtifactComment, ArtifactFile, ArtifactVersion

Level = AccessGrant.Level
Action = ProjectActivity.Action
Reason = ArtifactVersion.Reason
# Saves happen every few seconds. Those of one person within this time make one version.
ONE_VERSION = timedelta(minutes=10)
MAX_VERSIONS = 200


def require_edit(user, artifact):
    if not Artifact.objects.visible_to(user, Level.EDIT).filter(pk=artifact.pk).exists():
        raise PermissionDenied("You can open this, but not change it.")


def _place(artifact) -> dict:
    where = {"project": str(artifact.project_id)} if artifact.project_id else {}
    return {"kind": artifact.kind} | where


@transaction.atomic
def create(
    user,
    *,
    kind: str,
    title: str,
    content: dict | None = None,
    project: Project | None = None,
    source_message=None,
    reason: str = Reason.CREATED,
    by_ai: bool = False,
    request=None,
) -> Artifact:
    if project is not None:
        require(user, project, Level.EDIT)
    content = contents.check(kind, contents.empty(kind) if content is None else content)
    artifact = Artifact.objects.create(
        kind=kind,
        title=title[:200],
        owner=user,
        project=project,
        source_message=source_message,
        content=content,
        changed_by=user,
        changed_at=timezone.now(),
    )
    ArtifactVersion.objects.create(
        artifact=artifact, number=1, reason=reason, by_ai=by_ai, content=content, author=user
    )
    detail = _place(artifact) | {"by_ai": by_ai}
    record("artifacts.create", request=request, actor=user, target=artifact, detail=detail)
    note_activity(artifact.project_id, user, Action.ARTIFACT_ADDED, artifact.title)
    return artifact


def _lock(user, artifact, revision: int | None = None) -> Artifact:
    require_edit(user, artifact)
    locked = Artifact.objects.select_for_update().get(pk=artifact.pk)
    if revision is not None and locked.revision != revision:
        raise Conflict("Someone else changed this in the meantime. Open it again first.")
    return locked


@transaction.atomic
def save(request, artifact, *, content, revision: int, by_ai=False) -> Artifact:
    user = request.user
    artifact = _lock(user, artifact, revision)
    content = contents.keep_sources(contents.check(artifact.kind, content), artifact.content)
    if content == artifact.content:
        return artifact
    latest = artifact.versions.defer("content").first()
    if not by_ai and _goes_on(latest, user):
        ArtifactVersion.objects.filter(pk=latest.pk).update(
            content=content, updated_at=timezone.now()
        )
    else:
        _add_version(artifact, user, content, Reason.EDITED, by_ai=by_ai)
        record("artifacts.change", request=request, target=artifact, detail=_place(artifact))
        note_activity(artifact.project_id, user, Action.ARTIFACT_CHANGED, artifact.title)
    return _hold(artifact, user, content)


def _goes_on(latest, user) -> bool:
    return (
        latest.reason == Reason.EDITED
        and latest.author_id == user.pk
        and not latest.name
        and not latest.by_ai
        and latest.created_at > timezone.now() - ONE_VERSION
    )


def _hold(artifact, user, content) -> Artifact:
    artifact.content = content
    artifact.revision += 1
    artifact.changed_by = user
    artifact.changed_at = timezone.now()
    artifact.save()
    return artifact


def _add_version(artifact, user, content, reason, **about) -> ArtifactVersion:
    numbers = artifact.versions.values_list("number", flat=True)
    made = ArtifactVersion.objects.create(
        artifact=artifact,
        number=(numbers.first() or 0) + 1,
        reason=reason,
        content=content,
        author=user,
        **about,
    )
    # The oldest go first, but never the first of all or one that a person named.
    extra = len(numbers.all()) - MAX_VERSIONS
    if extra > 0:
        old = artifact.versions.filter(name="", number__gt=1).order_by("number")[:extra]
        ArtifactVersion.objects.filter(pk__in=list(old.values_list("pk", flat=True))).delete()
    return made


@transaction.atomic
def rename(request, artifact, *, title: str | None = None, **values) -> Artifact:
    artifact = _lock(request.user, artifact)
    if title:
        artifact.title = title
    if "project" in values and values["project"] != artifact.project:
        project = values["project"]
        if artifact.owner_id != request.user.pk:
            raise PermissionDenied("Only its owner can move this.")
        if project is not None:
            require(request.user, project, Level.EDIT)
        artifact.project = project
        note_activity(artifact.project_id, request.user, Action.ARTIFACT_ADDED, artifact.title)
    artifact.save()
    record("artifacts.update", request=request, target=artifact, detail=_place(artifact))
    return artifact


@transaction.atomic
def name_version(request, artifact, name: str) -> ArtifactVersion:
    """Keep what is there now under a name. Later changes begin a new version."""
    artifact = _lock(request.user, artifact)
    latest = artifact.versions.select_related("author").first()
    if latest.name:
        latest = _add_version(artifact, request.user, artifact.content, Reason.EDITED)
    latest.name = name
    latest.save(update_fields=["name", "updated_at"])
    return latest


@transaction.atomic
def restore(request, artifact, version, *, revision: int) -> Artifact:
    """Go back by going forward: what was there before stays in the history."""
    artifact = _lock(request.user, artifact, revision)
    _add_version(
        artifact, request.user, version.content, Reason.RESTORED, restored_from=version.number
    )
    detail = _place(artifact) | {"version": version.number}
    record("artifacts.restore", request=request, target=artifact, detail=detail)
    note_activity(artifact.project_id, request.user, Action.ARTIFACT_CHANGED, artifact.title)
    return _hold(artifact, request.user, version.content)


@transaction.atomic
def delete(request, artifact):
    require_edit(request.user, artifact)
    artifact.deleted_at = timezone.now()
    artifact.save(update_fields=["deleted_at", "updated_at"])
    record("artifacts.delete", request=request, target=artifact, detail=_place(artifact))
    note_activity(artifact.project_id, request.user, Action.ARTIFACT_DELETED, artifact.title)


def duplicate(request, artifact) -> Artifact:
    """A copy with pictures of its own, so that erasing one leaves the other whole."""
    text, copies = json.dumps(artifact.content), []
    for file in artifact.files.filter(role=ArtifactFile.Role.IMAGE):
        new = uuid.uuid4()
        text = text.replace(str(file.pk), str(new))
        copies.append((file, new))
    project = artifact.project
    if project and not Project.objects.visible_to(request.user, Level.EDIT).filter(pk=project.pk):
        project = None  # A reader's copy is their own.
    with transaction.atomic():
        made = create(
            request.user,
            kind=artifact.kind,
            title=f"{artifact.title[:190]} (copy)",
            content=json.loads(text),
            project=project,
            request=request,
        )
        for file, new in copies:
            with store.path_of(file).open("rb") as source:
                add_file(made, source, name=file.name, media_type=file.media_type, pk=new)
    return made


# --- pictures


def add_file(artifact, source, *, name, media_type, role=ArtifactFile.Role.IMAGE, pk=None):
    file = ArtifactFile(
        id=pk or uuid.uuid4(), artifact=artifact, role=role, name=name[:300], media_type=media_type
    )
    file.size = store.write(store.path_of(file), source)
    file.save()
    return file


def upload_image(request, artifact, upload) -> ArtifactFile:
    require_edit(request.user, artifact)
    media_type = store.image_type(upload.read(16))
    upload.seek(0)
    if media_type is None:
        raise ValidationError({"file": ["Only PNG, JPEG, GIF and WebP pictures can be added."]})
    if store.too_large(upload.size):
        raise ValidationError({"file": ["This picture is too large."]})
    return add_file(artifact, upload, name=upload.name, media_type=media_type)


# --- comments


@transaction.atomic
def add_comment(request, artifact, *, text, anchor=None, parent=None, quote="") -> ArtifactComment:
    require_edit(request.user, artifact)
    if parent is not None:
        if parent.artifact_id != artifact.pk or parent.parent_id:
            raise ValidationError({"parent": ["This comment is not in the document."]})
        anchor, quote = None, ""
    return ArtifactComment.objects.create(
        artifact=artifact,
        anchor=anchor,
        parent=parent,
        author=request.user,
        author_name=request.user.display_name,
        text=text,
        quote=quote,
    )


def change_comment(request, comment, *, text=None, resolved=None) -> ArtifactComment:
    require_edit(request.user, comment.artifact)
    if text is not None:
        if comment.author_id != request.user.pk:
            raise PermissionDenied("Only the person who wrote a comment can change it.")
        comment.text = text
    if resolved is not None:
        comment.resolved_at = timezone.now() if resolved else None
    comment.save()
    return comment


def delete_comment(request, comment):
    require_edit(request.user, comment.artifact)
    if request.user.pk not in {comment.author_id, comment.artifact.owner_id}:
        raise PermissionDenied("Only its author or the owner of the document can delete this.")
    comment.delete()
