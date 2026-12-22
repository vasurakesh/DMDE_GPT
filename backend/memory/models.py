from django.conf import settings
from django.db import models
from django.db.models import Q

from access.models import AccessGrant
from chat.models import CitationBase, Message
from core.models import BaseModel
from projects.models import Project


class MemoryQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Every read of a memory starts here."""
        return self.filter(
            Q(scope=Memory.Scope.USER, user=user)
            | Q(scope=Memory.Scope.ORGANIZATION)
            | Q(project__in=Project.objects.visible_to(user).values("pk"))
        )

    def editable_by(self, user):
        editable = Project.objects.visible_to(user, AccessGrant.Level.EDIT)
        mine = Q(scope=Memory.Scope.USER, user=user) | Q(project__in=editable.values("pk"))
        if "memory.admin" in user.permission_codes:
            mine |= Q(scope=Memory.Scope.ORGANIZATION)
        return self.filter(mine)


class Memory(BaseModel):
    """One thing to know in later conversations. Only a person adds it, never a model by itself."""

    class Scope(models.TextChoices):
        USER = "user", "One person"
        PROJECT = "project", "One project"
        ORGANIZATION = "organization", "Everyone"

    class Kind(models.TextChoices):
        PREFERENCE = "preference", "Preference"
        FACT = "fact", "Fact"
        DECISION = "decision", "Decision"

    scope = models.CharField(max_length=12, choices=Scope.choices)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, related_name="memories"
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, null=True, related_name="memories"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.FACT)
    text = models.CharField(max_length=1000)
    is_enabled = models.BooleanField(default=True)
    source_message = models.ForeignKey(
        Message, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # Which answers were given it, so that a person can see what an answer knew.
    used_in = models.ManyToManyField(Message, related_name="memories")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    objects = MemoryQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "memories"
        constraints = [
            models.CheckConstraint(
                condition=Q(scope="user", user__isnull=False, project__isnull=True)
                | Q(scope="project", user__isnull=True, project__isnull=False)
                | Q(scope="organization", user__isnull=True, project__isnull=True),
                name="memory_belongs_to_its_scope",
            )
        ]

    def __str__(self):
        return self.text[:60]


class NoteQuerySet(models.QuerySet):
    def visible_to(self, user, level=AccessGrant.Level.VIEW):
        """Every read of a note starts here. A note without a project is its author's alone."""
        projects = Project.objects.visible_to(user, level).values("pk")
        return self.filter(Q(project=None, author=user) | Q(project__in=projects), deleted_at=None)


class Note(BaseModel):
    """Something that a person wrote down, or an answer that they kept."""

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notes"
    )
    project = models.ForeignKey(Project, on_delete=models.CASCADE, null=True, related_name="notes")
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, help_text="Markdown.")
    source_message = models.ForeignKey(
        Message, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    is_answer = models.BooleanField(default=False, help_text="Kept from an answer.")
    # Rises with each change, so that two people cannot overwrite each other unseen.
    revision = models.PositiveIntegerField(default=1)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = NoteQuerySet.as_manager()

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.title


class NoteCitation(CitationBase):
    """A copy, because the conversation is private and may be deleted before the note."""

    note = models.ForeignKey(Note, on_delete=models.CASCADE, related_name="citations")

    class Meta(CitationBase.Meta):
        constraints = [
            models.UniqueConstraint(fields=["note", "number"], name="note_citation_number_once")
        ]
