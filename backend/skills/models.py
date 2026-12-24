from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from access.grants import granted_ids
from core.models import BaseModel
from projects.models import Project

SKILL = "skill"


class SkillQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Every read of a skill starts here: one's own, those for everyone, and shared ones."""
        projects = Skill.projects.through.objects.filter(
            project__in=Project.objects.visible_to(user).values("pk")
        )
        shared = Q(pk__in=granted_ids(user, SKILL)) | Q(pk__in=projects.values("skill"))
        return self.filter(
            Q(owner=user) | (Q(is_enabled=True, approved__isnull=False) & (Q(owner=None) | shared)),
            deleted_at=None,
        )


class Skill(BaseModel):
    """Instructions that an agent follows for one kind of work, in the layout of a SKILL.md."""

    class Category(models.TextChoices):
        WRITING = "writing", "Writing"
        RESEARCH = "research", "Research"
        DATA = "data", "Data"
        MEETINGS = "meetings", "Meetings and projects"
        MEDIA = "media", "Video and media"
        DEVELOPMENT = "development", "Software"
        OTHER = "other", "Other"

    name = models.CharField(max_length=64)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.OTHER)
    # Empty for the skills that come with DMDEGPT.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="skills",
    )
    is_enabled = models.BooleanField(default=True, help_text="An administrator can turn it off.")
    # The version that a reviewer approved last. Nobody but the owner gets any other one.
    approved = models.ForeignKey(
        "SkillVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    projects = models.ManyToManyField(Project, related_name="skills", blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = SkillQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "name"],
                condition=Q(deleted_at=None),
                nulls_distinct=False,
                name="skill_name_once_per_owner",
            )
        ]

    def __str__(self):
        return self.name

    @property
    def is_builtin(self) -> bool:
        return self.owner_id is None

    @property
    def latest(self) -> "SkillVersion":
        return self.versions.all()[0]  # Not first(), which would ignore what was prefetched.

    def version_for(self, user) -> "SkillVersion | None":
        """What this person would run. Only the author may run text that nobody has reviewed."""
        if self.owner_id == user.pk and self.is_enabled and self.latest.is_usable_by_author:
            return self.latest
        return self.approved if self.is_enabled else None


class SkillVersion(BaseModel):
    """One state of a skill. It never changes, and its package is known by its hash."""

    class Origin(models.TextChoices):
        WRITTEN = "written", "Written here"
        IMPORTED = "imported", "Imported from a file"
        BUILTIN = "builtin", "Comes with DMDEGPT"

    class Status(models.TextChoices):
        DRAFT = "draft", "Not submitted for review"
        PENDING = "pending", "Waiting for review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    origin = models.CharField(max_length=10, choices=Origin.choices)
    status = models.CharField(max_length=10, choices=Status.choices)
    description = models.CharField(max_length=1024)
    instructions = models.TextField(help_text="The text of the SKILL.md after its header.")
    license = models.CharField(max_length=200, blank=True)
    compatibility = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    # What it declared and DMDEGPT has. The tool broker refuses everything else.
    tools = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    unknown_tools = ArrayField(models.CharField(max_length=100), default=list, blank=True)
    files = models.JSONField(default=list, help_text="Path and size of each file beside SKILL.md.")
    findings = models.JSONField(default=list, help_text="What a reviewer should look at.")
    sha256 = models.CharField(max_length=64)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=1000, blank=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["skill", "number"], name="skill_version_once")
        ]

    def __str__(self):
        return f"{self.skill_id} v{self.number}"

    @property
    def is_usable_by_author(self) -> bool:
        """Text written here can only ask for what its author may do anyway. Files need a review."""
        return (
            self.origin == self.Origin.WRITTEN
            and not self.files
            and self.status != self.Status.REJECTED
        )

    @property
    def scripts(self) -> list[str]:
        return [f["path"] for f in self.files if f["kind"] == "script"]


class SkillExecution(BaseModel):
    """That a skill was used, or one of its scripts was run."""

    class Outcome(models.TextChoices):
        DONE = "done", "Done"
        FAILED = "failed", "Failed"
        STOPPED = "stopped", "Stopped at a limit"

    version = models.ForeignKey(SkillVersion, on_delete=models.CASCADE, related_name="executions")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    run = models.UUIDField(null=True, blank=True, help_text="The run of the agent.")
    script = models.CharField(max_length=300, blank=True, help_text="Empty for the instructions.")
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    exit_code = models.IntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.version_id} {self.outcome}"
