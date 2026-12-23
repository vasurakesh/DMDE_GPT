from django.conf import settings
from django.db import models
from django.db.models import Q

from access.grants import granted_ids
from access.models import AccessGrant
from core.models import BaseModel
from models_registry.models import ReasoningLevel, RegisteredModel

PROJECT = "project"


class ProjectQuerySet(models.QuerySet):
    def visible_to(self, user, level=AccessGrant.Level.VIEW):
        """Every read of a project starts here: its owner and its members."""
        return self.filter(
            Q(owner=user) | Q(pk__in=granted_ids(user, PROJECT, level)), deleted_at=None
        )


class Project(BaseModel):
    """Work that belongs together. Its members are the access grants on it."""

    name = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="projects"
    )
    # Empty means that each member's own choice counts.
    default_model = models.ForeignKey(
        RegisteredModel, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reasoning_level = models.CharField(
        max_length=10, choices=[("auto", "Auto"), *ReasoningLevel.choices], blank=True
    )
    answer_from_sources = models.BooleanField(
        default=True, help_text="New chats search the sources of the project."
    )
    use_memory = models.BooleanField(
        default=True, help_text="Answers use what the project has remembered."
    )
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = ProjectQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def instruction(self) -> "ProjectInstruction | None":
        return self.instructions.order_by("-number").first()


class ProjectInstruction(BaseModel):
    """Changing the instructions adds a version, so that an answer names the ones it followed."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="instructions")
    number = models.PositiveIntegerField()
    text = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["project", "number"], name="instruction_number_once")
        ]

    def __str__(self):
        return f"{self.project_id} v{self.number}"


class ProjectActivity(BaseModel):
    """What members can see of the project's history. The audit log is a separate record."""

    class Action(models.TextChoices):
        CREATED = "created", "created the project"
        CHANGED = "changed", "changed the settings"
        INSTRUCTIONS = "instructions", "changed the instructions"
        MEMBERS = "members", "changed the members"
        LEFT = "left", "left the project"
        OWNER = "owner", "became the owner"
        NOTEBOOK_ADDED = "notebook_added", "added the notebook"
        NOTEBOOK_DELETED = "notebook_deleted", "deleted the notebook"
        LIBRARY_LINKED = "library_linked", "connected the library"
        LIBRARY_UNLINKED = "library_unlinked", "disconnected the library"
        FILE_ADDED = "file_added", "added the file"
        FILE_UPDATED = "file_updated", "uploaded a new version of"
        FILE_DELETED = "file_deleted", "deleted the file"
        NOTE_ADDED = "note_added", "added the note"
        NOTE_CHANGED = "note_changed", "changed the note"
        NOTE_DELETED = "note_deleted", "deleted the note"
        ARTIFACT_ADDED = "artifact_added", "added"
        ARTIFACT_CHANGED = "artifact_changed", "changed"
        ARTIFACT_DELETED = "artifact_deleted", "deleted"
        MEMORY_ADDED = "memory_added", "added to the memory"
        MEMORY_CHANGED = "memory_changed", "changed the memory"
        MEMORY_DELETED = "memory_deleted", "removed something from the memory"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="activities")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    subject = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "project activities"
        indexes = [models.Index(fields=["project", "-created_at"])]

    def __str__(self):
        return f"{self.action} {self.subject}"


def note_activity(project_id, user, action: ProjectActivity.Action, subject: str = ""):
    """Call it inside the transaction of the change. Without a project it does nothing.

    The caller leaves the subject empty where the name is not for every member, such as that of a
    restricted document, and for a memory, which has to be gone once it is deleted.
    """
    if project_id is not None:
        ProjectActivity.objects.create(
            project_id=project_id, actor=user, action=action, subject=subject[:300]
        )
