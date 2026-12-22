from rest_framework import serializers

from chat.serializers import CitationSerializer
from core.fields import VisibleProjectField

from .models import Memory, Note


class MemorySerializer(serializers.ModelSerializer):
    project = VisibleProjectField(required=False, allow_null=True)
    message = serializers.UUIDField(
        write_only=True, required=False, help_text="The message that it was taken from."
    )
    created_by_name = serializers.CharField(
        source="created_by.display_name", default="", read_only=True
    )
    conversation = serializers.SerializerMethodField(
        help_text="Where it was taken from, for the person whose conversation that is."
    )

    class Meta:
        model = Memory
        fields = [
            "id",
            "scope",
            "project",
            "kind",
            "text",
            "is_enabled",
            "message",
            "conversation",
            "created_by_name",
            "created_at",
            "updated_at",
        ]

    def get_conversation(self, memory) -> str | None:
        source = memory.source_message
        if source is None or source.conversation.user_id != self.context["request"].user.pk:
            return None
        return None if source.conversation.deleted_at else str(source.conversation_id)

    def validate(self, data):
        if self.instance is not None and data.keys() - {"text", "kind", "is_enabled"}:
            raise serializers.ValidationError("Only the text, the kind and the switch can change.")
        return data


class NoteBriefSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source="author.display_name", read_only=True)
    preview = serializers.SerializerMethodField()

    class Meta:
        model = Note
        fields = [
            "id",
            "project",
            "title",
            "preview",
            "is_answer",
            "author_name",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_preview(self, note) -> str:
        return " ".join(note.body[:400].split())[:200]


class NoteSerializer(serializers.ModelSerializer):
    """Make the context with `context_for`, which finds out which citations may be opened."""

    project = VisibleProjectField(required=False, allow_null=True)
    project_name = serializers.CharField(source="project.name", default=None, read_only=True)
    message = serializers.UUIDField(
        write_only=True, required=False, help_text="The answer to keep, with its citations."
    )
    author_name = serializers.CharField(source="author.display_name", read_only=True)
    changed_by_name = serializers.CharField(
        source="changed_by.display_name", default="", read_only=True
    )
    citations = CitationSerializer(many=True, read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Note
        fields = [
            "id",
            "project",
            "project_name",
            "title",
            "body",
            "is_answer",
            "revision",
            "message",
            "author_name",
            "changed_by_name",
            "citations",
            "can_edit",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["is_answer"]
        extra_kwargs = {
            "body": {"max_length": 200_000},
            "revision": {
                "required": False,
                "help_text": "Send back the one you read. A newer one refuses the change.",
            },
        }

    def get_can_edit(self, note) -> bool:
        user = self.context["request"].user
        if "chat.use" not in user.permission_codes:
            return False
        return Note.objects.visible_to(user, "edit").filter(pk=note.pk).exists()

    def validate(self, data):
        if self.instance is None:
            data.pop("revision", None)
            return data
        if "revision" not in data:
            raise serializers.ValidationError({"revision": ["Send the revision that you read."]})
        if data.keys() - {"title", "body", "revision"}:
            raise serializers.ValidationError("Only the title and the text can change.")
        return data
