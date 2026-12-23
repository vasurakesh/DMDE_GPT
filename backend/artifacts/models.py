from django.conf import settings
from django.db import models
from django.db.models import Q

from access.models import AccessGrant
from chat.models import Message
from core.models import BaseModel
from projects.models import Project


class ArtifactQuerySet(models.QuerySet):
    def visible_to(self, user, level=AccessGrant.Level.VIEW):
        """Every read of an artifact starts here. Without a project it is its owner's alone."""
        projects = Project.objects.visible_to(user, level).values("pk")
        return self.filter(Q(project=None, owner=user) | Q(project__in=projects), deleted_at=None)


class Artifact(BaseModel):
    """Something that a person makes and keeps: a document, a presentation, a quiz."""

    class Kind(models.TextChoices):
        DOCUMENT = "document", "Document"
        SLIDES = "slides", "Presentation"
        SHEET = "sheet", "Spreadsheet"
        WHITEBOARD = "whiteboard", "Whiteboard"
        DASHBOARD = "dashboard", "Dashboard"
        APP = "app", "App"
        CARDS = "cards", "Flashcards"
        QUIZ = "quiz", "Quiz"

    kind = models.CharField(max_length=12, choices=Kind.choices)
    title = models.CharField(max_length=200)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="artifacts"
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, null=True, blank=True, related_name="artifacts"
    )
    source_message = models.ForeignKey(
        Message, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    # Its shape depends on the kind. See content.py.
    content = models.JSONField()
    # Rises with each save, so that two people cannot overwrite each other unseen.
    revision = models.PositiveIntegerField(default=1)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    changed_at = models.DateTimeField(help_text="When the content was last saved.")
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = ArtifactQuerySet.as_manager()

    class Meta:
        ordering = ["-changed_at"]
        indexes = [models.Index(fields=["owner", "-changed_at"])]

    def __str__(self):
        return self.title


class ArtifactVersion(BaseModel):
    """The content as it was. The newest one is what the artifact holds now."""

    class Reason(models.TextChoices):
        CREATED = "created", "Created"
        IMPORTED = "imported", "Imported from a file"
        EDITED = "edited", "Edited"
        RESTORED = "restored", "Restored from an earlier version"

    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    name = models.CharField(max_length=100, blank=True, help_text="Given by a person, to keep it.")
    reason = models.CharField(max_length=10, choices=Reason.choices)
    restored_from = models.PositiveIntegerField(null=True, blank=True)
    by_ai = models.BooleanField(default=False, help_text="An AI model wrote the content.")
    content = models.JSONField()
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["artifact", "number"], name="artifact_version_once")
        ]

    def __str__(self):
        return f"{self.artifact_id} v{self.number}"


class ArtifactComment(BaseModel):
    """A remark on a place in a document. The document marks the place with the anchor."""

    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE, related_name="comments")
    anchor = models.UUIDField(null=True, blank=True)
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="replies"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    author_name = models.CharField(max_length=150)  # Also for comments from a Word file.
    text = models.CharField(max_length=4000)
    quote = models.CharField(max_length=300, blank=True, help_text="The words it is about.")
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return self.text[:60]


class ArtifactFile(BaseModel):
    """A picture in an artifact, or the file that it was imported from."""

    class Role(models.TextChoices):
        IMAGE = "image", "Image"
        ORIGINAL = "original", "Original file"

    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE, related_name="files")
    role = models.CharField(max_length=10, choices=Role.choices)
    name = models.CharField(max_length=300)
    media_type = models.CharField(max_length=100)
    size = models.PositiveBigIntegerField()

    def __str__(self):
        return self.name


class StudioJob(BaseModel):
    """Work that takes a while: writing with a model, and reading or making files."""

    class Task(models.TextChoices):
        CREATE = "create", "Create with AI"
        ASSIST = "assist", "Help with AI"
        IMPORT = "import", "Import a file"
        EXPORT = "export", "Make a file"

    class Status(models.TextChoices):
        QUEUED = "queued", "Waiting"
        RUNNING = "running", "Working"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="studio_jobs"
    )
    artifact = models.ForeignKey(
        Artifact, on_delete=models.CASCADE, null=True, blank=True, related_name="jobs"
    )
    task = models.CharField(max_length=10, choices=Task.choices)
    request = models.JSONField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    step = models.CharField(max_length=120, blank=True, help_text="What is happening now.")
    partial = models.TextField(blank=True, help_text="What the model has written so far.")
    result = models.JSONField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True)
    cancel_requested = models.BooleanField(default=False)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status"]), models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"{self.task} {self.status}"
