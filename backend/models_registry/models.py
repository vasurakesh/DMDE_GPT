from django.conf import settings
from django.db import models

from core.models import BaseModel


class ReasoningLevel(models.TextChoices):
    FAST = "fast", "Fast"
    BALANCED = "balanced", "Balanced"
    DEEP = "deep", "Deep"
    MAXIMUM = "maximum", "Maximum"


class ModelProvider(BaseModel):
    """A local inference server."""

    class Kind(models.TextChoices):
        OLLAMA = "ollama", "Ollama"
        VLLM = "vllm", "vLLM"
        LLAMACPP = "llamacpp", "llama.cpp"

    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    base_url = models.CharField(max_length=300)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class RegisteredModel(BaseModel):
    class Role(models.TextChoices):
        CHAT = "chat", "Chat"
        EMBEDDING = "embedding", "Embeddings"
        RERANKING = "reranking", "Reranking"

    provider = models.ForeignKey(ModelProvider, on_delete=models.PROTECT, related_name="models")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CHAT)
    engine_name = models.CharField(max_length=200, help_text="The name the engine knows it by.")
    display_name = models.CharField(max_length=120)
    description = models.CharField(max_length=300, blank=True)
    context_tokens = models.PositiveIntegerField(default=8192)
    max_output_tokens = models.PositiveIntegerField(default=2048)
    max_parallel = models.PositiveIntegerField(
        default=2, help_text="Requests the engine may run at once. Others wait in the queue."
    )
    temperature = models.FloatField(default=0.7)
    reasoning = models.JSONField(
        default=dict,
        blank=True,
        help_text="Engine setting for each reasoning level. Empty if the model cannot reason.",
    )
    query_prefix = models.CharField(
        max_length=500,
        blank=True,
        help_text="Text that an embedding model expects in front of a search query.",
    )
    is_active = models.BooleanField(default=False)
    is_default = models.BooleanField(default=False)

    class Meta:
        ordering = ["display_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "engine_name", "role"], name="model_once_per_provider"
            ),
            models.UniqueConstraint(
                fields=["role"], condition=models.Q(is_default=True), name="one_default_per_role"
            ),
            models.CheckConstraint(
                condition=models.Q(is_default=False) | models.Q(is_active=True),
                name="default_model_is_active",
            ),
        ]

    def __str__(self):
        return self.display_name


class ModelUsage(BaseModel):
    class Outcome(models.TextChoices):
        COMPLETE = "complete", "Complete"
        STOPPED = "stopped", "Stopped"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    model = models.ForeignKey(RegisteredModel, on_delete=models.PROTECT, related_name="usage")
    message_id = models.UUIDField(null=True)
    tokens_in = models.PositiveIntegerField(null=True)
    tokens_out = models.PositiveIntegerField(null=True)
    queue_ms = models.PositiveIntegerField(null=True)
    first_token_ms = models.PositiveIntegerField(null=True)
    duration_ms = models.PositiveIntegerField(null=True)
    outcome = models.CharField(max_length=10, choices=Outcome.choices)

    class Meta:
        indexes = [models.Index(fields=["-created_at"]), models.Index(fields=["user"])]

    def __str__(self):
        return f"{self.model_id} {self.outcome}"
