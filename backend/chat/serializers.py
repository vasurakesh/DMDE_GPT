from django.conf import settings
from django.db.models import prefetch_related_objects
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from accounts.serializers import REASONING_CHOICES
from core.fields import VisibleProjectField
from knowledge.models import Document
from memory.models import Memory

from .models import Citation, Conversation, Message


class ConversationSerializer(serializers.ModelSerializer):
    project = VisibleProjectField(
        required=False, allow_null=True, help_text="A chat can be moved into a project once."
    )
    project_name = serializers.CharField(source="project.name", default=None, read_only=True)

    class Meta:
        model = Conversation
        fields = [
            "id",
            "project",
            "project_name",
            "title",
            "is_pinned",
            "is_temporary",
            "current_message",
            "last_message_at",
            "created_at",
        ]
        read_only_fields = ["last_message_at", "created_at"]
        extra_kwargs = {"title": {"allow_blank": False}}

    def validate_current_message(self, message):
        if message is None or message.conversation_id != getattr(self.instance, "pk", None):
            raise serializers.ValidationError("This message is not in the conversation.")
        return message

    def validate_is_temporary(self, value):
        if self.instance is not None and value != self.instance.is_temporary:
            raise serializers.ValidationError("This can only be chosen for a new chat.")
        return value


class CitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Citation
        fields = [
            "number",
            "chunk",
            "document",
            "title",
            "heading_path",
            "page",
            "quote",
            "is_weak",
            "is_available",
        ]
        read_only_fields = fields

    heading_path = serializers.ListField(child=serializers.CharField(), read_only=True)
    is_available = serializers.SerializerMethodField(
        help_text="False once the document was deleted or closed to this person."
    )

    def get_is_available(self, citation) -> bool:
        return citation.chunk_id is not None and citation.document_id in self.context["readable"]

    def to_representation(self, citation):
        data = super().to_representation(citation)
        if not data["is_available"]:
            data |= {"quote": "", "title": "", "heading_path": [], "page": None}
        return data


class SourcesSerializer(serializers.Serializer):
    """Without any choice, everything the person can read is searched.

    In a project that means the sources of the project, and never those of another.
    """

    libraries = serializers.ListField(child=serializers.UUIDField(), max_length=100, default=list)
    documents = serializers.ListField(child=serializers.UUIDField(), max_length=100, default=list)
    projects = serializers.ListField(child=serializers.UUIDField(), max_length=100, default=list)


def readable_documents(user, citations) -> set:
    """Those of the cited documents that this person may open now."""
    visible = Document.objects.visible_to(user).filter(pk__in=citations.values("document"))
    return set(visible.values_list("pk", flat=True))


class UsedMemorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Memory
        fields = ["id", "scope", "text"]
        read_only_fields = fields


class AgentChangeSerializer(serializers.Serializer):
    step = serializers.UUIDField()
    title = serializers.CharField(help_text="The name of the tool.")
    detail = serializers.CharField()
    status = serializers.ChoiceField(
        choices=["done", "failed", "refused", "declined", "interrupted"]
    )


class MessageSerializer(serializers.ModelSerializer):
    """Make it with `for_user`, which finds out which citations the person may still open."""

    sources = SourcesSerializer(allow_null=True, read_only=True)
    citations = CitationSerializer(many=True, read_only=True)
    model_name = serializers.CharField(source="model.display_name", default=None, read_only=True)
    instructions_version = serializers.IntegerField(
        source="instruction.number",
        default=None,
        read_only=True,
        help_text="The version of the project's instructions that this answer was given.",
    )
    memories = UsedMemorySerializer(
        many=True, read_only=True, help_text="What this answer was told from memory."
    )

    run = serializers.SerializerMethodField(help_text="The run of the agent that answers.")
    changes = serializers.SerializerMethodField(
        help_text="What the agent made or changed, or was not allowed to, whatever its text says."
    )

    class Meta:
        model = Message
        fields = [
            "id",
            "parent",
            "role",
            "content",
            "reasoning",
            "status",
            "error",
            "model",
            "model_name",
            "reasoning_level",
            "context_trimmed",
            "hit_length_limit",
            "sources",
            "mode",
            "grounding",
            "sources_partial",
            "citations",
            "instructions_version",
            "memories",
            "run",
            "changes",
            "created_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.UUIDField(allow_null=True))
    def get_run(self, message):
        run = getattr(message, "run", None)
        return str(run.pk) if run else None

    @extend_schema_field(AgentChangeSerializer(many=True))
    def get_changes(self, message):
        return AgentChangeSerializer(self.context["changes"].get(message.pk, []), many=True).data

    @staticmethod
    def context_for(user, messages) -> dict:
        from agents.changes import changes_for

        cited = Citation.objects.filter(message__in=messages)
        return {
            "readable": readable_documents(user, cited),
            "changes": changes_for(messages),
        }

    @classmethod
    def for_user(cls, user, messages: list[Message]):
        prefetch_related_objects(messages, "citations", "model", "instruction", "memories", "run")
        return cls(messages, many=True, context=cls.context_for(user, messages))


class AnswerOptionsSerializer(serializers.Serializer):
    model = serializers.UUIDField(allow_null=True, default=None)
    reasoning_level = serializers.ChoiceField(choices=REASONING_CHOICES, default="auto")


class AskSerializer(AnswerOptionsSerializer):
    content = serializers.CharField(max_length=settings.CHAT_MAX_INPUT_CHARS)
    parent = serializers.UUIDField(allow_null=True, default=None)
    sources = SourcesSerializer(
        allow_null=True, default=None, help_text="Leave it out for an answer without documents."
    )
    mode = serializers.ChoiceField(choices=Message.Mode.choices, default=Message.Mode.ASK)
    agent = serializers.UUIDField(
        allow_null=True, default=None, help_text="For the mode agent. Empty lets the AI choose."
    )
    skill = serializers.UUIDField(
        allow_null=True, default=None, help_text="For the mode agent: the skill to follow."
    )

    def validate(self, data):
        documents = (data["sources"] or {}).get("documents", [])
        if data["mode"] == Message.Mode.COMPARE and not 2 <= len(documents) <= 5:
            raise serializers.ValidationError({"sources": ["Choose two to five documents."]})
        return data


class AskResultSerializer(serializers.Serializer):
    question = MessageSerializer()
    answer = MessageSerializer()
    conversation = ConversationSerializer()
