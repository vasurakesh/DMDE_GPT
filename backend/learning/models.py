from django.conf import settings
from django.db import models
from django.utils import timezone

from artifacts.models import Artifact
from core.models import BaseModel


class CardProgress(BaseModel):
    """How well a person knows a card, and when they should see it again. Nobody else sees it."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="card_progress"
    )
    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE, related_name="+")
    card = models.CharField(max_length=40)
    due_at = models.DateTimeField()
    interval_days = models.FloatField(default=0)
    ease = models.FloatField(default=2.5)
    repetitions = models.PositiveIntegerField(default=0, help_text="Right answers in a row.")
    lapses = models.PositiveIntegerField(default=0, help_text="How often it was forgotten.")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "artifact", "card"], name="card_progress_once")
        ]
        indexes = [models.Index(fields=["user", "due_at"])]

    def __str__(self):
        return f"{self.user_id} {self.card}"


class CardReview(BaseModel):
    class Grade(models.TextChoices):
        AGAIN = "again", "Again"
        HARD = "hard", "Hard"
        GOOD = "good", "Good"
        EASY = "easy", "Easy"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE, related_name="+")
    card = models.CharField(max_length=40)
    grade = models.CharField(max_length=10, choices=Grade.choices)
    reviewed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["user", "-reviewed_at"])]

    def __str__(self):
        return f"{self.card} {self.grade}"


class QuizAttempt(BaseModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quiz_attempts"
    )
    artifact = models.ForeignKey(Artifact, on_delete=models.CASCADE, related_name="+")
    # Each with the question's id and text, the choice and whether it was right, because the
    # quiz may change afterwards.
    answers = models.JSONField()
    right = models.PositiveIntegerField()
    total = models.PositiveIntegerField()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "artifact", "-created_at"])]

    def __str__(self):
        return f"{self.right} of {self.total}"
