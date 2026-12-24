from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.utils import timezone

from core.models import BaseModel
from models_registry.models import ReasoningLevel, RegisteredModel
from projects.models import Project, ProjectInstruction


class ConversationQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Every read of a conversation starts here. Only its owner can see it.

        One in a project is closed as well while its owner is not a member of that project.
        """
        open_projects = Project.objects.visible_to(user).values("pk")
        return self.filter(
            models.Q(project=None) | models.Q(project__in=open_projects),
            user=user,
            deleted_at=None,
        ).exclude(expires_at__lt=timezone.now())


class Conversation(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations"
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, null=True, blank=True, related_name="conversations"
    )
    title = models.CharField(max_length=200, blank=True)
    is_pinned = models.BooleanField(default=False)
    is_temporary = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_message_at = models.DateTimeField(default=timezone.now)
    # The last message of the branch the user is looking at.
    current_message = models.ForeignKey(
        "Message", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    objects = ConversationQuerySet.as_manager()

    class Meta:
        ordering = ["-last_message_at"]
        indexes = [
            models.Index(fields=["user", "-last_message_at"]),
            GinIndex(fields=["title"], name="conversation_title_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self):
        return self.title or str(self.pk)


class Message(BaseModel):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting"
        STREAMING = "streaming", "Writing"
        COMPLETE = "complete", "Complete"
        STOPPED = "stopped", "Stopped"
        FAILED = "failed", "Failed"

    class Mode(models.TextChoices):
        ASK = "ask", "Answer"
        COMPARE = "compare", "Compare documents"
        TUTOR = "tutor", "Teach step by step"
        AGENT = "agent", "Work with tools"

    class Grounding(models.TextChoices):
        """How far an answer from documents was confirmed. Empty for answers without sources."""

        CITED = "cited", "Every citation fits"
        WEAK = "weak", "Some citations may not fit"
        UNCITED = "uncited", "No citations"
        NOT_FOUND = "not_found", "Nothing found"

    ACTIVE = (Status.PENDING, Status.STREAMING)

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    # Editing or regenerating adds a sibling under the same parent, so no answer is ever lost.
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="children"
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField(blank=True)
    reasoning = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.COMPLETE)
    error = models.CharField(max_length=300, blank=True)
    model = models.ForeignKey(RegisteredModel, on_delete=models.PROTECT, null=True, blank=True)
    reasoning_level = models.CharField(max_length=10, choices=ReasoningLevel.choices, blank=True)
    # True when older messages no longer fitted the model's context and were left out.
    context_trimmed = models.BooleanField(default=False)
    # True when the answer stopped at the model's output limit.
    hit_length_limit = models.BooleanField(default=False)
    # On a question: null for a chat without documents, or what to search. Two empty lists mean
    # everything the person can read.
    sources = models.JSONField(null=True, blank=True)
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.ASK)
    # On an answer from documents.
    grounding = models.CharField(max_length=10, choices=Grounding.choices, blank=True)
    # True when only parts of the chosen documents fitted the model.
    sources_partial = models.BooleanField(default=False)
    # The version of the project's instructions that the answer was given.
    instruction = models.ForeignKey(
        ProjectInstruction, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["conversation", "created_at"]),
            GinIndex(fields=["content"], name="message_content_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self):
        return f"{self.role} {self.pk}"


class CitationBase(BaseModel):
    """The exact passage behind a number in a text."""

    number = models.PositiveSmallIntegerField()
    # The title and the quote outlive the document, so that an old answer can still be understood.
    chunk = models.ForeignKey(
        "knowledge.DocumentChunk", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    document = models.ForeignKey(
        "knowledge.Document", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    title = models.CharField(max_length=300)
    heading_path = models.JSONField(default=list)
    page = models.PositiveIntegerField(null=True)
    quote = models.TextField()
    score = models.FloatField(help_text="How well the passage supports the sentence, from 0 to 1.")
    is_weak = models.BooleanField(default=False)

    class Meta:
        abstract = True
        ordering = ["number"]


class Citation(CitationBase):
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="citations")

    class Meta(CitationBase.Meta):
        constraints = [
            models.UniqueConstraint(fields=["message", "number"], name="citation_number_once")
        ]

    def __str__(self):
        return f"{self.message_id} [{self.number}]"
