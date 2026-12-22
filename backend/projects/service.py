"""Everything that changes a project itself. Its files, notes and memory have their own services."""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from access.grants import describe, grants_on, replace_grants
from access.models import AccessGrant
from audit.service import record
from core.exceptions import Conflict
from knowledge import tasks
from knowledge.models import KnowledgeLibrary

from .models import PROJECT, Project, ProjectActivity, ProjectInstruction, note_activity

Level = AccessGrant.Level
Action = ProjectActivity.Action
FIRST_NOTEBOOK = "Project files"


def require(user, project, level):
    if not Project.objects.visible_to(user, level).filter(pk=project.pk).exists():
        raise PermissionDenied("You do not have the rights to do this in this project.")


@transaction.atomic
def create(request, serializer) -> Project:
    project = serializer.save(owner=request.user)
    KnowledgeLibrary.objects.create(name=FIRST_NOTEBOOK, owner=request.user, project=project)
    record("projects.create", request=request, target=project, detail={"name": project.name})
    note_activity(project.pk, request.user, Action.CREATED)
    return project


@transaction.atomic
def update(request, serializer):
    require(request.user, serializer.instance, Level.MANAGE)
    before = {name: getattr(serializer.instance, name) for name in serializer.validated_data}
    project = serializer.save()
    changed = {
        name: str(value)
        for name, value in serializer.validated_data.items()
        if before[name] != value
    }
    if changed:
        record("projects.update", request=request, target=project, detail=changed)
        note_activity(project.pk, request.user, Action.CHANGED)


@transaction.atomic
def set_instructions(request, project, text: str) -> ProjectInstruction:
    require(request.user, project, Level.MANAGE)
    Project.objects.select_for_update().get(pk=project.pk)
    current = project.instruction
    if text == (current.text if current else ""):
        raise Conflict("The instructions are the same as before.")
    number = current.number + 1 if current else 1
    made = ProjectInstruction.objects.create(
        project=project, number=number, text=text, created_by=request.user
    )
    record("projects.instructions", request=request, target=project, detail={"version": number})
    note_activity(project.pk, request.user, Action.INSTRUCTIONS, f"to version {number}")
    return made


@transaction.atomic
def set_members(request, project, grants):
    require(request.user, project, Level.MANAGE)
    replace_grants(PROJECT, project.pk, grants)
    _members_changed("projects.members", request, project, {"grants": describe(grants)})
    note_activity(project.pk, request.user, Action.MEMBERS)


@transaction.atomic
def leave(request, project):
    if project.owner_id == request.user.pk:
        raise Conflict("The owner cannot leave. Delete the project, or ask for another owner.")
    if not grants_on(PROJECT, project.pk).filter(user=request.user).delete()[0]:
        raise Conflict("You are a member through a group, so you cannot leave by yourself.")
    _members_changed("projects.leave", request, project, {})
    note_activity(project.pk, request.user, Action.LEFT)


@transaction.atomic
def delete(request, project):
    require(request.user, project, Level.MANAGE)
    project.deleted_at = timezone.now()
    project.save(update_fields=["deleted_at", "updated_at"])
    _members_changed("projects.delete", request, project, {"name": project.name})


@transaction.atomic
def set_owner(request, project, owner):
    previous, project.owner = project.owner, owner
    project.save(update_fields=["owner", "updated_at"])
    detail = {"from": previous.username, "to": owner.username}
    _members_changed("projects.set_owner", request, project, detail)
    note_activity(project.pk, owner, Action.OWNER)


def _members_changed(action, request, project, detail):
    record(action, request=request, target=project, detail=detail)
    # The search index names who may read each document of the project.
    transaction.on_commit(lambda: tasks.sync_project.delay(str(project.pk)))
