from django.conf import settings
from rest_framework import serializers

from accounts.serializers import REASONING_CHOICES

from .models import Conversation, Message


class ConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conversation
        fields = [
            "id",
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


class MessageSerializer(serializers.ModelSerializer):
    model_name = serializers.CharField(source="model.display_name", default=None, read_only=True)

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
            "created_at",
        ]
        read_only_fields = fields


class AnswerOptionsSerializer(serializers.Serializer):
    model = serializers.UUIDField(allow_null=True, default=None)
    reasoning_level = serializers.ChoiceField(choices=REASONING_CHOICES, default="auto")


class AskSerializer(AnswerOptionsSerializer):
    content = serializers.CharField(max_length=settings.CHAT_MAX_INPUT_CHARS)
    parent = serializers.UUIDField(allow_null=True, default=None)


class AskResultSerializer(serializers.Serializer):
    question = MessageSerializer()
    answer = MessageSerializer()
    conversation = ConversationSerializer()
