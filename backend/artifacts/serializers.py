from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from chat.serializers import SourcesSerializer
from core.fields import VisibleProjectField

from . import assist, converter, generate, slides
from .content import DIFFICULTIES
from .models import Artifact, ArtifactComment, ArtifactFile, ArtifactVersion, StudioJob


@extend_schema_field(OpenApiTypes.OBJECT)
class ContentField(serializers.JSONField):
    """Its shape depends on the kind of artifact."""


class ArtifactBriefSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    project_name = serializers.CharField(source="project.name", default=None, read_only=True)

    class Meta:
        model = Artifact
        fields = [
            "id",
            "kind",
            "title",
            "project",
            "project_name",
            "owner_name",
            "created_at",
            "changed_at",
        ]
        read_only_fields = fields


class ArtifactSerializer(ArtifactBriefSerializer):
    content = ContentField(read_only=True)
    changed_by_name = serializers.CharField(
        source="changed_by.display_name", default="", read_only=True
    )
    can_edit = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    original = serializers.SerializerMethodField(help_text="The file that it was imported from.")

    class Meta(ArtifactBriefSerializer.Meta):
        fields = [
            *ArtifactBriefSerializer.Meta.fields,
            "content",
            "revision",
            "changed_by_name",
            "can_edit",
            "is_owner",
            "original",
        ]
        read_only_fields = fields

    def get_can_edit(self, artifact) -> bool:
        return self.context["can_edit"]

    def get_is_owner(self, artifact) -> bool:
        return artifact.owner_id == self.context["request"].user.pk

    def get_original(self, artifact) -> str | None:
        found = artifact.files.filter(role=ArtifactFile.Role.ORIGINAL).first()
        return str(found.pk) if found else None


class NewArtifactSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=Artifact.Kind.choices)
    title = serializers.CharField(max_length=200)
    project = VisibleProjectField(required=False, allow_null=True)
    content = ContentField(required=False, help_text="Leave it out to begin with an empty one.")
    message = serializers.UUIDField(required=False, help_text="The answer that it was made from.")


class ChangeArtifactSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    project = VisibleProjectField(required=False, allow_null=True)


class SaveSerializer(serializers.Serializer):
    content = ContentField()
    revision = serializers.IntegerField(help_text="The one that the change began from.")


class SavedSerializer(serializers.Serializer):
    revision = serializers.IntegerField()
    changed_at = serializers.DateTimeField()


class ArtifactVersionSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.display_name", default="", read_only=True)

    class Meta:
        model = ArtifactVersion
        fields = [
            "number",
            "name",
            "reason",
            "restored_from",
            "by_ai",
            "author_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ArtifactVersionContentSerializer(ArtifactVersionSerializer):
    content = ContentField(read_only=True)

    class Meta(ArtifactVersionSerializer.Meta):
        fields = [*ArtifactVersionSerializer.Meta.fields, "content"]
        read_only_fields = fields


class NameVersionSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)


class RestoreSerializer(serializers.Serializer):
    revision = serializers.IntegerField()


class ReplySerializer(serializers.ModelSerializer):
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = ArtifactComment
        fields = ["id", "author_name", "text", "created_at", "is_mine"]
        read_only_fields = fields

    def get_is_mine(self, comment) -> bool:
        return comment.author_id == self.context["request"].user.pk


class CommentSerializer(ReplySerializer):
    replies = ReplySerializer(many=True, read_only=True)

    class Meta(ReplySerializer.Meta):
        fields = [*ReplySerializer.Meta.fields, "anchor", "quote", "resolved_at", "replies"]
        read_only_fields = fields


class NewCommentSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=4000)
    anchor = serializers.UUIDField(required=False, allow_null=True)
    parent = serializers.UUIDField(required=False, allow_null=True)
    quote = serializers.CharField(max_length=300, required=False, allow_blank=True)


class ChangeCommentSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=4000, required=False)
    resolved = serializers.BooleanField(required=False)


class ArtifactFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ArtifactFile
        fields = ["id", "name", "media_type", "size"]
        read_only_fields = fields


class ImageUploadSerializer(serializers.Serializer):
    file = serializers.FileField()


# --- work with a model, and files


class StudioJobSerializer(serializers.ModelSerializer):
    result = ContentField(read_only=True, allow_null=True)

    class Meta:
        model = StudioJob
        fields = [
            "id",
            "task",
            "status",
            "step",
            "partial",
            "result",
            "error",
            "artifact",
            "created_at",
        ]
        read_only_fields = fields


class GenerateOptionsSerializer(serializers.Serializer):
    """Each kind of artifact uses only its own."""

    style = serializers.ChoiceField(choices=list(generate.STYLES), required=False, allow_blank=True)
    length = serializers.ChoiceField(choices=list(generate.LENGTHS), required=False)
    count = serializers.IntegerField(min_value=1, max_value=40, required=False)
    theme = serializers.ChoiceField(choices=[t["id"] for t in slides.THEMES], required=False)
    diagram = serializers.ChoiceField(choices=list(generate.DIAGRAMS), required=False)
    difficulty = serializers.ChoiceField(choices=DIFFICULTIES, required=False, allow_blank=True)
    sheet = serializers.UUIDField(required=False, help_text="The figures of a dashboard.")


class GenerateArtifactSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=Artifact.Kind.choices)
    prompt = serializers.CharField(max_length=20_000)
    project = VisibleProjectField(required=False, allow_null=True)
    sources = SourcesSerializer(
        required=False, allow_null=True, help_text="Leave it out to work without documents."
    )
    model = serializers.UUIDField(required=False, allow_null=True)
    options = GenerateOptionsSerializer(required=False)

    def validate(self, data):
        count, most = (data.get("options") or {}).get("count"), 30
        if data["kind"] == Artifact.Kind.SLIDES:
            most = 20
        if count and count > most:
            raise serializers.ValidationError({"options": [f"At most {most} at a time."]})
        return data


class AssistSerializer(serializers.Serializer):
    action = serializers.ChoiceField(
        choices=sorted({a for v in assist.ACTIONS.values() for a in v})
    )
    text = serializers.CharField(
        max_length=200_000, required=False, allow_blank=True, default="", help_text="Markdown."
    )
    instruction = serializers.CharField(
        max_length=8000, required=False, allow_blank=True, default=""
    )
    sources = SourcesSerializer(required=False, allow_null=True, default=None)
    model = serializers.UUIDField(required=False, allow_null=True)
    options = ContentField(
        required=False,
        default=dict,
        help_text="rows, area and cell of a spreadsheet; layout, diagram, data, count, difficulty.",
    )

    def validate(self, data):
        if data["action"] not in assist.ACTIONS[self.context["kind"]]:
            raise serializers.ValidationError({"action": ["This editor cannot do that."]})
        if not isinstance(data["options"], dict):
            raise serializers.ValidationError({"options": ["This is not an object."]})
        needed = "instruction" if data["action"] in _NEED_INSTRUCTION else None
        if data["action"] in _NEED_TEXT:
            needed = "text"
        if needed and not data[needed].strip():
            raise serializers.ValidationError({needed: ["This is needed."]})
        return data


_NEED_INSTRUCTION = {
    *("custom", "tone", "translate", "slide", "formula", "diagram", "widgets", "change")
}
_NEED_TEXT = {*("rewrite", "grammar", "shorten", "expand", "summarize", "format", "continue")}


class ExportSerializer(serializers.Serializer):
    format = serializers.ChoiceField(
        choices=sorted({f for formats in converter.EXPORTS.values() for f in formats})
    )
    version = serializers.IntegerField(required=False, allow_null=True)

    def validate_format(self, value):
        if value not in converter.EXPORTS.get(self.context["kind"], []):
            raise serializers.ValidationError("This cannot be saved in that format.")
        return value


class ImportSerializer(serializers.Serializer):
    file = serializers.FileField()
    project = VisibleProjectField(required=False, allow_null=True)


class SlideOptionsSerializer(serializers.Serializer):
    themes = serializers.ListField(child=serializers.DictField())
    layouts = serializers.ListField(child=serializers.DictField())
