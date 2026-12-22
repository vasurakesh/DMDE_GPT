"""Everything that changes memories and notes."""

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from access.models import AccessGrant
from audit.service import record
from chat.models import CitationBase, Conversation, Message
from core.exceptions import Conflict
from projects.models import Project, ProjectActivity, note_activity
from projects.service import require

from .models import Memory, Note, NoteCitation

Level = AccessGrant.Level
Action = ProjectActivity.Action
MAX_MEMORIES = 200


def _own_message(user, pk) -> Message | None:
    """A message to keep something from. A temporary chat leaves nothing behind."""
    if pk is None:
        return None
    visible = Conversation.objects.visible_to(user)
    message = get_object_or_404(
        Message.objects.select_related("conversation"), pk=pk, conversation__in=visible
    )
    if message.conversation.is_temporary:
        raise Conflict("Nothing can be kept from a temporary chat.")
    return message


# --- memories


def _siblings(memory):
    return Memory.objects.filter(scope=memory.scope, user=memory.user, project=memory.project)


def _check(memory):
    others = _siblings(memory).exclude(pk=memory.pk)
    if others.filter(text__iexact=memory.text).exists():
        raise ValidationError({"text": ["This is remembered already."]})
    if memory._state.adding and others.count() >= MAX_MEMORIES:
        raise Conflict(f"At most {MAX_MEMORIES} can be remembered here. Delete some first.")


def _audit(action, request, memory, **detail):
    """Says that a memory changed. Its words stay out of the log, unless they are for everyone."""
    detail["scope"] = memory.scope
    if memory.project_id:
        detail["project"] = str(memory.project_id)
    if memory.scope == Memory.Scope.ORGANIZATION:
        detail["text"] = memory.text
    record(action, request=request, target=memory, detail=detail)


@transaction.atomic
def add_memory(request, *, scope, project=None, message=None, **values) -> Memory:
    user = request.user
    if scope == Memory.Scope.PROJECT:
        if project is None:
            raise ValidationError({"project": ["Choose the project."]})
        require(user, project, Level.EDIT)
    elif project is not None:
        raise ValidationError({"project": ["Only a project's memory has a project."]})
    if scope == Memory.Scope.ORGANIZATION and "memory.admin" not in user.permission_codes:
        raise PermissionDenied("Only an administrator can add something for everyone.")
    memory = Memory(
        scope=scope,
        project=project,
        user=user if scope == Memory.Scope.USER else None,
        source_message=_own_message(user, message),
        created_by=user,
        **values,
    )
    _check(memory)
    memory.save()
    _audit("memory.add", request, memory)
    note_activity(memory.project_id, user, Action.MEMORY_ADDED)
    return memory


def _require_editable(user, memory):
    if not Memory.objects.editable_by(user).filter(pk=memory.pk).exists():
        raise PermissionDenied("You do not have the rights to change this.")


@transaction.atomic
def change_memory(request, memory, **values):
    _require_editable(request.user, memory)
    for name, value in values.items():
        setattr(memory, name, value)
    _check(memory)
    memory.save()
    _audit("memory.change", request, memory, fields=sorted(values))
    note_activity(memory.project_id, request.user, Action.MEMORY_CHANGED)


@transaction.atomic
def delete_memory(request, memory):
    """Erased at once: whoever deletes a memory expects it to be gone."""
    _require_editable(request.user, memory)
    _audit("memory.delete", request, memory)
    note_activity(memory.project_id, request.user, Action.MEMORY_DELETED)
    memory.delete()


@transaction.atomic
def forget_everything(request):
    count, _ = Memory.objects.filter(scope=Memory.Scope.USER, user=request.user).delete()
    record("memory.delete_all", request=request, detail={"scope": "user", "rows": count})


# --- notes


@transaction.atomic
def add_note(request, *, title, body, project: Project | None = None, message=None) -> Note:
    """Write a note, or keep an answer together with its citations."""
    if project is not None:
        require(request.user, project, Level.EDIT)
    source = _own_message(request.user, message)
    is_answer = source is not None and source.role == Message.Role.ASSISTANT
    note = Note.objects.create(
        author=request.user,
        changed_by=request.user,
        project=project,
        title=title,
        body=body,
        source_message=source,
        is_answer=is_answer,
    )
    if is_answer:
        names = [f.name for f in CitationBase._meta.get_fields() if f.name not in _ROW_FIELDS]
        NoteCitation.objects.bulk_create(
            NoteCitation(note=note, **{name: getattr(citation, name) for name in names})
            for citation in source.citations.select_related("chunk", "document")
        )
    record("notes.add", request=request, target=note, detail=_place(note))
    note_activity(note.project_id, request.user, Action.NOTE_ADDED, note.title)
    return note


_ROW_FIELDS = {"id", "created_at", "updated_at"}


def _place(note) -> dict:
    return {"project": str(note.project_id)} if note.project_id else {}


@transaction.atomic
def change_note(request, note, *, revision, **values):
    _require_note(request.user, note)
    note = Note.objects.select_for_update().get(pk=note.pk)
    if note.revision != revision:
        raise Conflict("Someone else changed this note in the meantime. Open it again first.")
    for name, value in values.items():
        setattr(note, name, value)
    note.revision += 1
    note.changed_by = request.user
    note.save()
    record("notes.change", request=request, target=note, detail=_place(note))
    _note_changed(note, request.user)
    return note


def _note_changed(note, user):
    """One line for a stretch of editing, not one for every time that it was saved."""
    latest = ProjectActivity.objects.filter(project=note.project_id).first()
    same = latest and (latest.actor_id, latest.action, latest.subject) == (
        user.pk,
        Action.NOTE_CHANGED,
        note.title[:300],
    )
    if not same:
        note_activity(note.project_id, user, Action.NOTE_CHANGED, note.title)


@transaction.atomic
def delete_note(request, note):
    _require_note(request.user, note)
    note.deleted_at = timezone.now()
    note.save(update_fields=["deleted_at", "updated_at"])
    record("notes.delete", request=request, target=note, detail=_place(note))
    note_activity(note.project_id, request.user, Action.NOTE_DELETED, note.title)


def _require_note(user, note):
    if not Note.objects.visible_to(user, Level.EDIT).filter(pk=note.pk).exists():
        raise PermissionDenied("You can read the notes of this project, but not change them.")
