from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from access.models import AccessGrant
from artifacts.models import Artifact
from chat.models import Message
from core.models import BaseModel
from knowledge.models import Document, DocumentChunk
from models_registry.models import RegisteredModel
from projects.models import Project
from skills.models import SkillVersion


class Agent(BaseModel):
    """A role for the model: what it is told, and which tools it may ask for."""

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    description = models.CharField(
        max_length=300, help_text="When to choose it. The orchestrator reads this."
    )
    instructions = models.TextField(blank=True)
    tools = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    max_steps = models.PositiveSmallIntegerField(
        default=12, validators=[MinValueValidator(1), MaxValueValidator(50)]
    )
    is_enabled = models.BooleanField(default=True)
    is_builtin = models.BooleanField(default=False)
    is_changed = models.BooleanField(
        default=False, help_text="An administrator changed it, so an update leaves it alone."
    )

    class Meta:
        ordering = ["-is_builtin", "name"]

    def __str__(self):
        return self.name


class Workflow(BaseModel):
    """Steps that a person put together, to run again and again."""

    name = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="workflows"
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, null=True, blank=True, related_name="workflows"
    )
    graph = models.JSONField(help_text="The steps and the arrows between them. See workflows.py.")
    revision = models.PositiveIntegerField(default=1)
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Queries(models.QuerySet):
        def visible_to(self, user, level=AccessGrant.Level.VIEW):
            """Every read of a workflow starts here. Without a project it is its owner's alone."""
            projects = Project.objects.visible_to(user, level).values("pk")
            return self.filter(
                Q(project=None, owner=user) | Q(project__in=projects), deleted_at=None
            )

    objects = Queries.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Run(BaseModel):
    """Work of an agent, of a research or of a workflow.

    Everything that it needs to go on is in this row and in its steps. A worker can stop at any
    time, and another one continues. While a run waits for a person, no worker is busy with it.
    """

    class Kind(models.TextChoices):
        AGENT = "agent", "Agent"
        RESEARCH = "research", "Research"
        FINDING = "finding", "One question of a research"
        ANALYSIS = "analysis", "Analysis of documents"
        WORKFLOW = "workflow", "Workflow"

    class Status(models.TextChoices):
        QUEUED = "queued", "Waiting to start"
        RUNNING = "running", "Working"
        WAITING = "waiting", "Paused"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    class WaitingFor(models.TextChoices):
        APPROVAL = "approval", "Your approval"
        PLAN = "plan", "Your view of the plan"
        PARTS = "parts", "Its parts"

    ACTIVE = (Status.QUEUED, Status.RUNNING, Status.WAITING)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="runs"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    title = models.CharField(max_length=200)
    goal = models.TextField()
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, null=True, blank=True, related_name="runs"
    )
    # The answer in a chat that this run writes.
    message = models.OneToOneField(
        Message, on_delete=models.CASCADE, null=True, blank=True, related_name="run"
    )
    workflow = models.ForeignKey(
        Workflow, on_delete=models.SET_NULL, null=True, blank=True, related_name="runs"
    )
    # Work that was handed to another run. The key says which part of the parent it is.
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="parts"
    )
    parent_key = models.CharField(max_length=60, blank=True)
    agent = models.ForeignKey(Agent, on_delete=models.SET_NULL, null=True, blank=True)
    skill = models.ForeignKey(
        SkillVersion, on_delete=models.SET_NULL, null=True, blank=True, related_name="runs"
    )
    model = models.ForeignKey(RegisteredModel, on_delete=models.PROTECT, null=True, blank=True)
    # Null means everything that the person can read, within the project if there is one.
    sources = models.JSONField(null=True, blank=True)
    options = models.JSONField(default=dict, blank=True)
    state = models.JSONField(default=dict, blank=True, help_text="How far it is.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    waiting_for = models.CharField(max_length=10, choices=WaitingFor.choices, blank=True)
    step_text = models.CharField(max_length=160, blank=True, help_text="What is happening now.")
    partial = models.TextField(blank=True, help_text="What the model is writing.")
    result = models.TextField(blank=True, help_text="Markdown.")
    artifact = models.ForeignKey(
        Artifact, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    error = models.CharField(max_length=300, blank=True)
    # Rises each time that a worker takes it. A worker with an old number may not write any more.
    turn = models.PositiveIntegerField(default=0)
    # How often a worker was lost while it was busy with this.
    losses = models.PositiveSmallIntegerField(default=0)
    # Rises when something happened that a waiting run may go on for.
    signal = models.PositiveIntegerField(default=0)
    queued_at = models.DateTimeField(null=True, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Queries(models.QuerySet):
        def visible_to(self, user):
            """Every read of a run starts here. It shows what only its person may read."""
            projects = Project.objects.visible_to(user).values("pk")
            return self.filter(Q(project=None) | Q(project__in=projects), user=user)

    objects = Queries.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["parent", "parent_key"],
                condition=Q(parent__isnull=False),
                name="one_run_per_part",
            )
        ]

    def __str__(self):
        return self.title

    @property
    def root_id(self):
        """Where evidence is collected. Parts of parts do not exist outside of workflows."""
        root = self
        while root.parent is not None:
            root = root.parent
        return root.pk


class Step(BaseModel):
    """One use of a tool. The model's view of a run is made of these."""

    class Status(models.TextChoices):
        ASKING = "asking", "Waiting for approval"
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"
        REFUSED = "refused", "Refused"
        DECLINED = "declined", "Declined"
        INTERRUPTED = "interrupted", "Interrupted"

    OPEN = (Status.ASKING, Status.RUNNING)

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="steps")
    number = models.PositiveIntegerField()
    tool = models.CharField(max_length=40)
    reason = models.CharField(max_length=500, blank=True, help_text="In the model's words.")
    arguments = models.JSONField(default=dict)
    output = models.TextField(blank=True, help_text="What the model was told.")
    data = models.JSONField(default=dict, help_text="What the page shows.")
    status = models.CharField(max_length=12, choices=Status.choices)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["number"]
        constraints = [models.UniqueConstraint(fields=["run", "number"], name="step_number_once")]

    def __str__(self):
        return f"{self.run_id} #{self.number} {self.tool}"


class Approval(BaseModel):
    """A question to a person. The answer counts for exactly these arguments, and only once."""

    class Decision(models.TextChoices):
        PENDING = "pending", "Waiting"
        APPROVED = "approved", "Approved"
        DECLINED = "declined", "Declined"
        EXPIRED = "expired", "Not answered in time"

    step = models.OneToOneField(Step, on_delete=models.CASCADE, related_name="approval")
    question = models.CharField(max_length=300)
    preview = models.TextField(blank=True, help_text="What would be written or changed.")
    digest = models.CharField(max_length=64, help_text="Of the tool and its arguments.")
    decision = models.CharField(
        max_length=10, choices=Decision.choices, default=Decision.PENDING, db_index=True
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return self.question


class Evidence(BaseModel):
    """A passage that a run has read, under the number that the model cites it by."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="evidence")
    number = models.PositiveIntegerField()
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="+")
    section = models.ForeignKey(DocumentChunk, on_delete=models.CASCADE, related_name="+")
    start = models.PositiveIntegerField()
    end = models.PositiveIntegerField()

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["run", "number"], name="evidence_number_once"),
            models.UniqueConstraint(
                fields=["run", "section", "start", "end"], name="evidence_once"
            ),
        ]

    def __str__(self):
        return f"{self.run_id} [{self.number}]"
