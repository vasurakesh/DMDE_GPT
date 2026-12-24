from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import OuterRef, Q, Subquery

from access.grants import granted_ids, grants_on
from access.models import AccessGrant
from core.models import BaseModel
from models_registry.models import RegisteredModel
from projects.models import PROJECT, Project

LIBRARY = "library"
DOCUMENT = "document"


class LibraryQuerySet(models.QuerySet):
    def visible_to(self, user, level=AccessGrant.Level.VIEW):
        """Every read of a library starts here: its owner, and those it is shared with.

        A notebook follows its project, and nothing else opens it.
        """
        own = Q(owner=user) | Q(pk__in=granted_ids(user, LIBRARY, level))
        return self.filter(
            (Q(project=None) & own)
            | Q(project__in=Project.objects.visible_to(user, level).values("pk")),
            deleted_at=None,
        )

    def of_project(self, project):
        """The project's notebooks, and the libraries that are connected to it."""
        connected = KnowledgeLibrary.linked_projects.through.objects.filter(project=project)
        return self.filter(Q(project=project) | Q(pk__in=connected.values("knowledgelibrary")))


class KnowledgeLibrary(BaseModel):
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="libraries"
    )
    # A library inside a project is called a notebook. It belongs to the project, not to a person.
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, null=True, blank=True, related_name="notebooks"
    )
    # Projects whose answers may use this library, for those members who can open it themselves.
    linked_projects = models.ManyToManyField(Project, related_name="linked_libraries", blank=True)
    # Files added in a chat go here. Each person has one, and it cannot be shared.
    is_personal = models.BooleanField(default=False)
    # Set by an administrator who approved the material. Research tells the two kinds apart.
    is_imported = models.BooleanField(
        default=False, help_text="Material from outside of the organization."
    )
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = LibraryQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "knowledge libraries"
        constraints = [
            models.UniqueConstraint(
                fields=["owner"], condition=Q(is_personal=True), name="one_personal_library"
            )
        ]

    def __str__(self):
        return self.name

    @property
    def holder_id(self):
        """The person who may always do everything here."""
        return self.project.owner_id if self.project_id else self.owner_id

    def grants(self):
        if self.project_id:
            return grants_on(PROJECT, self.project_id)
        return grants_on(LIBRARY, self.pk)


class DocumentQuerySet(models.QuerySet):
    def live(self):
        """Not deleted, by itself or together with its library or project."""
        return self.filter(
            deleted_at=None, library__deleted_at=None, library__project__deleted_at=None
        )

    def visible_to(self, user, level=AccessGrant.Level.VIEW):
        """Every read of a document starts here.

        A document follows its library. A restricted one is open only to the library's owner and
        managers, and to those named on the document itself. In a notebook they also have to be
        members of the project.
        """
        managed = KnowledgeLibrary.objects.visible_to(user, AccessGrant.Level.MANAGE).values("pk")
        library = KnowledgeLibrary.objects.visible_to(user, level).values("pk")
        reachable = Q(library__project=None) | Q(
            library__project__in=Project.objects.visible_to(user).values("pk")
        )
        return self.live().filter(
            Q(library__in=managed)
            | Q(is_restricted=False, library__in=library)
            | (Q(is_restricted=True, pk__in=granted_ids(user, DOCUMENT, level)) & reachable)
        )

    def with_latest(self):
        """Adds latest_id: the newest version, whether or not it is ready."""
        latest = DocumentVersion.objects.filter(document=OuterRef("pk")).order_by("-number")
        return self.annotate(latest_id=Subquery(latest.values("pk")[:1]))


class Document(BaseModel):
    library = models.ForeignKey(
        KnowledgeLibrary, on_delete=models.CASCADE, related_name="documents"
    )
    title = models.CharField(max_length=300)
    tags = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    is_restricted = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # The version that answers use. It changes only when a newer one is completely indexed.
    current_version = models.ForeignKey(
        "DocumentVersion", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = DocumentQuerySet.as_manager()

    class Meta:
        ordering = ["title"]
        indexes = [
            GinIndex(fields=["title"], name="document_title_trgm", opclasses=["gin_trgm_ops"]),
            GinIndex(fields=["tags"], name="document_tags"),
        ]

    def __str__(self):
        return self.title


class DocumentVersion(BaseModel):
    class Status(models.TextChoices):
        QUEUED = "queued", "Waiting"
        PROCESSING = "processing", "Being read"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    file_name = models.CharField(max_length=255)
    # Relative to the file store. The name comes from the version's id, never from the person.
    file_path = models.CharField(max_length=200)
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    kind = models.CharField(max_length=20, blank=True, help_text="Found by reading the content.")
    page_count = models.PositiveIntegerField(null=True)
    # Shown to people and never searched, so plain JSON is enough.
    metadata = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["document", "number"], name="version_number_once")
        ]

    def __str__(self):
        return f"{self.document_id} v{self.number}"


class DocumentChunk(BaseModel):
    """A piece of a version. A section is what the model reads, and its parts are what is searched.

    A part is exactly section.text[start:end], on one page.
    """

    version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name="chunks")
    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="parts"
    )
    position = models.PositiveIntegerField()
    text = models.TextField()
    heading_path = ArrayField(models.CharField(max_length=300), default=list)
    page = models.PositiveIntegerField(null=True)
    boxes = models.JSONField(default=list, help_text="Places on the page, as fractions of it.")
    start = models.PositiveIntegerField(default=0)
    end = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["version", "position"], name="chunk_position_once")
        ]

    def __str__(self):
        return f"{self.version_id} #{self.position}"


class VersionIndex(BaseModel):
    """Which embedding models have the vectors of a version, so that two can exist side by side."""

    version = models.ForeignKey(DocumentVersion, on_delete=models.CASCADE, related_name="indexes")
    model = models.ForeignKey(RegisteredModel, on_delete=models.CASCADE, related_name="+")
    vectors = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "model"], name="version_indexed_once")
        ]

    def __str__(self):
        return f"{self.version_id} {self.model_id}"


class IngestionJob(BaseModel):
    class Step(models.TextChoices):
        CHECK = "check", "Checking the file"
        READ = "read", "Reading text and pages"
        SPLIT = "split", "Splitting into passages"
        INDEX = "index", "Adding to the search index"

    class Status(models.TextChoices):
        QUEUED = "queued", "Waiting"
        RUNNING = "running", "Running"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    version = models.OneToOneField(DocumentVersion, on_delete=models.CASCADE, related_name="job")
    step = models.CharField(max_length=10, choices=Step.choices, default=Step.CHECK)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.CharField(max_length=300, blank=True)
    progress = models.PositiveSmallIntegerField(default=0, help_text="Percent of the current step.")
    # Set again and again while a worker is busy with it. An old value means the worker is gone.
    heartbeat_at = models.DateTimeField(null=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["status", "created_at"])]

    def __str__(self):
        return f"{self.version_id} {self.step} {self.status}"


def _between(low, high):
    return [MinValueValidator(low), MaxValueValidator(high)]


class RetrievalSettings(models.Model):
    """One row, changed under Administration, Knowledge."""

    # The embedding model whose index answers searches. During a re-index this stays the old one.
    search_model = models.ForeignKey(
        RegisteredModel, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    candidates = models.PositiveSmallIntegerField(default=24, validators=_between(5, 100))
    passages = models.PositiveSmallIntegerField(default=6, validators=_between(1, 30))
    minimum_score = models.FloatField(default=0.005, validators=_between(0, 1))
    expand_queries = models.BooleanField(default=True)
    part_tokens = models.PositiveSmallIntegerField(default=300, validators=_between(100, 1000))
    section_tokens = models.PositiveSmallIntegerField(default=1300, validators=_between(300, 6000))

    def __str__(self):
        return "Retrieval settings"

    @classmethod
    def load(cls) -> "RetrievalSettings":
        return cls.objects.get_or_create(pk=1)[0]
