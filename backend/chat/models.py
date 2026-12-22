from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models
from django.utils import timezone

from core.models import BaseModel
from models_registry.models import ReasoningLevel, RegisteredModel


class ConversationQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Every read of a conversation starts here. Only its owner can see it."""
        return self.filter(user=user, deleted_at=None).exclude(expires_at__lt=timezone.now())


class Conversation(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations"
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
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["conversation", "created_at"]),
            GinIndex(fields=["content"], name="message_content_trgm", opclasses=["gin_trgm_ops"]),
        ]

    def __str__(self):
        return f"{self.role} {self.pk}"
