from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from access.grants import grants_on
from access.models import AccessGrant
from accounts.models import User, UserGroup

from .models import (
    LIBRARY,
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    KnowledgeLibrary,
    RetrievalSettings,
)

Level = AccessGrant.Level
CHANGE_KINDS = [("added", "Added"), ("removed", "Removed"), ("changed", "Changed")]


class LibrarySerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    document_count = serializers.IntegerField(read_only=True, default=0)
    level = serializers.SerializerMethodField(help_text="What the person asking may do here.")
    is_shared = serializers.SerializerMethodField()

    class Meta:
        model = KnowledgeLibrary
        fields = [
            "id",
            "name",
            "description",
            "is_personal",
            "owner_name",
            "document_count",
            "level",
            "is_shared",
            "updated_at",
        ]
        read_only_fields = ["is_personal", "updated_at"]

    @extend_schema_field(serializers.ChoiceField(choices=Level.choices))
    def get_level(self, library):
        user = self.context["request"].user
        if library.owner_id == user.pk:
            return Level.MANAGE
        groups = {g.pk for g in user.user_groups.all()}
        mine = {
            g.level
            for g in grants_on(LIBRARY, library.pk)
            if g.principal == "everyone" or g.user_id == user.pk or g.group_id in groups
        }
        return next((lv for lv in (Level.MANAGE, Level.EDIT) if lv in mine), Level.VIEW)

    def get_is_shared(self, library) -> bool:
        return grants_on(LIBRARY, library.pk).exists()


class JobSerializer(serializers.ModelSerializer):
    step_name = serializers.CharField(source="get_step_display", read_only=True)

    class Meta:
        model = IngestionJob
        fields = ["step", "step_name", "status", "progress", "attempts", "error"]
        read_only_fields = fields


class VersionSerializer(serializers.ModelSerializer):
    job = JobSerializer(read_only=True)
    created_by_name = serializers.CharField(
        source="created_by.display_name", default="", read_only=True
    )

    class Meta:
        model = DocumentVersion
        fields = [
            "id",
            "number",
            "file_name",
            "size_bytes",
            "status",
            "kind",
            "page_count",
            "metadata",
            "created_by_name",
            "created_at",
            "job",
        ]
        read_only_fields = fields


class DocumentSerializer(serializers.ModelSerializer):
    library_name = serializers.CharField(source="library.name", read_only=True)
    latest = serializers.SerializerMethodField(help_text="The newest version, ready or not.")
    tags = serializers.ListField(
        child=serializers.CharField(max_length=40), max_length=20, required=False
    )

    class Meta:
        model = Document
        fields = [
            "id",
            "library",
            "library_name",
            "title",
            "tags",
            "is_restricted",
            "current_version",
            "latest",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["library", "is_restricted", "current_version"]

    @extend_schema_field(VersionSerializer)
    def get_latest(self, document):
        version = self.context.get("latest", {}).get(document.pk) or document.versions.first()
        return VersionSerializer(version).data

    def validate_tags(self, tags):
        return sorted({" ".join(tag.lower().split()) for tag in tags} - {""})


class DocumentDetailSerializer(DocumentSerializer):
    versions = VersionSerializer(many=True, read_only=True)
    level = serializers.SerializerMethodField(help_text="What the person asking may do with it.")

    class Meta(DocumentSerializer.Meta):
        fields = [*DocumentSerializer.Meta.fields, "versions", "level"]

    @extend_schema_field(serializers.ChoiceField(choices=Level.choices))
    def get_level(self, document):
        user = self.context["request"].user
        # Managing a document means managing its library.
        if KnowledgeLibrary.objects.visible_to(user, Level.MANAGE).filter(pk=document.library_id):
            return Level.MANAGE
        mine = Document.objects.visible_to(user, Level.EDIT).filter(pk=document.pk)
        return Level.EDIT if mine else Level.VIEW


class UploadSerializer(serializers.Serializer):
    file = serializers.FileField(allow_empty_file=True, max_length=None)


class GrantSerializer(serializers.Serializer):
    principal = serializers.ChoiceField(choices=AccessGrant.Principal.choices)
    user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), allow_null=True, default=None
    )
    group = serializers.PrimaryKeyRelatedField(
        queryset=UserGroup.objects.all(), allow_null=True, default=None
    )
    level = serializers.ChoiceField(choices=Level.choices)
    name = serializers.SerializerMethodField()

    def get_name(self, grant) -> str:
        if isinstance(grant, dict):
            return ""
        if grant.user:
            return grant.user.display_name
        return grant.group.name if grant.group else "Everyone"

    def validate(self, data):
        given = {"user": data["user"] is not None, "group": data["group"] is not None}
        wanted = {kind: data["principal"] == kind for kind in given}
        if given != wanted:
            raise serializers.ValidationError("Name exactly the person or the group.")
        return data


def _once(grants):
    keys = [(g["principal"], g["user"], g["group"]) for g in grants]
    if len(set(keys)) < len(keys):
        raise serializers.ValidationError("Someone is listed twice.")
    return grants


class LibraryAccessSerializer(serializers.Serializer):
    owner_name = serializers.CharField(read_only=True)
    grants = GrantSerializer(many=True)

    def validate_grants(self, grants):
        return _once(grants)


class DocumentAccessSerializer(serializers.Serializer):
    is_restricted = serializers.BooleanField()
    grants = GrantSerializer(many=True)

    def validate_grants(self, grants):
        return _once(grants)


class PrincipalSerializer(serializers.Serializer):
    principal = serializers.ChoiceField(choices=AccessGrant.Principal.choices)
    id = serializers.UUIDField()
    name = serializers.CharField()
    detail = serializers.CharField(allow_blank=True)


class SectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentChunk
        fields = ["id", "position", "text", "heading_path", "page"]
        read_only_fields = fields


class ChunkSerializer(serializers.ModelSerializer):
    """One searchable passage, with everything needed to show its place in the document."""

    document = serializers.UUIDField(source="version.document_id")
    title = serializers.CharField(source="version.document.title")
    library_name = serializers.CharField(source="version.document.library.name")
    version_number = serializers.IntegerField(source="version.number")
    section_position = serializers.IntegerField(source="parent.position")
    boxes = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=4, max_length=4),
        help_text="Left, top, right and bottom, as fractions of the page.",
    )

    class Meta:
        model = DocumentChunk
        fields = [
            "id",
            "document",
            "title",
            "library_name",
            "version",
            "version_number",
            "section_position",
            "start",
            "end",
            "text",
            "heading_path",
            "page",
            "boxes",
        ]
        read_only_fields = fields


class SearchSerializer(serializers.Serializer):
    query = serializers.CharField(max_length=1000)
    libraries = serializers.ListField(child=serializers.UUIDField(), max_length=100, default=list)
    documents = serializers.ListField(child=serializers.UUIDField(), max_length=100, default=list)
    limit = serializers.IntegerField(min_value=1, max_value=50, default=10)


class SearchHitSerializer(serializers.Serializer):
    score = serializers.FloatField(allow_null=True)
    chunk = ChunkSerializer()


class ChangeSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=CHANGE_KINDS)
    heading_path = serializers.ListField(child=serializers.CharField())
    old_text = serializers.CharField(allow_blank=True)
    new_text = serializers.CharField(allow_blank=True)
    old_page = serializers.IntegerField(allow_null=True)
    new_page = serializers.IntegerField(allow_null=True)


# --- administration


class RetrievalSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = RetrievalSettings
        fields = [
            "candidates",
            "passages",
            "minimum_score",
            "expand_queries",
            "part_tokens",
            "section_tokens",
        ]


class FailedJobSerializer(serializers.ModelSerializer):
    title = serializers.CharField(source="version.document.title")
    library_name = serializers.CharField(source="version.document.library.name")
    owner_name = serializers.CharField(source="version.document.library.owner.display_name")
    step_name = serializers.CharField(source="get_step_display")
    version = serializers.UUIDField(source="version_id")

    class Meta:
        model = IngestionJob
        fields = [
            "version",
            "title",
            "library_name",
            "owner_name",
            "step_name",
            "error",
            "finished_at",
        ]


class KnowledgeStatusSerializer(serializers.Serializer):
    documents = serializers.IntegerField()
    libraries = serializers.IntegerField()
    file_bytes = serializers.IntegerField()
    vectors = serializers.IntegerField(allow_null=True)
    waiting = serializers.IntegerField()
    running = serializers.IntegerField()
    failed = serializers.IntegerField()
    median_seconds = serializers.IntegerField(allow_null=True)
    embedding_model = serializers.CharField(allow_null=True)
    search_model = serializers.CharField(allow_null=True)
    reranking_model = serializers.CharField(allow_null=True)
    to_reindex = serializers.IntegerField()
    settings = RetrievalSettingsSerializer()
    failures = FailedJobSerializer(many=True)


class LibraryOwnerSerializer(serializers.ModelSerializer):
    """For administrators: whose it is and how large, but not what it contains."""

    owner = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    owner_is_active = serializers.BooleanField(source="owner.is_active", read_only=True)
    document_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = KnowledgeLibrary
        fields = ["id", "name", "owner", "owner_name", "owner_is_active", "document_count"]
        read_only_fields = ["name"]
