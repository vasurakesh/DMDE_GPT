from urllib.parse import urlsplit

from rest_framework import serializers

from .models import ModelProvider, ReasoningLevel, RegisteredModel


class ProviderSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModelProvider
        fields = ["id", "name", "kind", "base_url", "is_enabled"]

    def validate_base_url(self, value):
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            raise serializers.ValidationError("Enter an address such as http://ollama:11434.")
        if parts.username or parts.query or parts.fragment:
            raise serializers.ValidationError("Use only a scheme, host, port and path.")
        return value.rstrip("/")


class ReasoningMapField(serializers.DictField):
    """Maps DMDEGPT's reasoning levels to the value the engine expects."""

    child = serializers.JSONField()

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if set(value) - set(ReasoningLevel.values):
            raise serializers.ValidationError("Use only fast, balanced, deep and maximum.")
        if not all(isinstance(item, (bool, str)) for item in value.values()):
            raise serializers.ValidationError("Each level needs a text value, true or false.")
        return value


class RegisteredModelSerializer(serializers.ModelSerializer):
    provider_name = serializers.CharField(source="provider.name", read_only=True)
    reasoning = ReasoningMapField(required=False)

    class Meta:
        model = RegisteredModel
        fields = [
            "id",
            "provider",
            "provider_name",
            "role",
            "engine_name",
            "display_name",
            "description",
            "context_tokens",
            "max_output_tokens",
            "max_parallel",
            "temperature",
            "reasoning",
            "query_prefix",
            "is_active",
            "is_default",
        ]
        read_only_fields = ["is_default"]
        extra_kwargs = {
            "context_tokens": {"min_value": 1024, "max_value": 2_000_000},
            "max_output_tokens": {"min_value": 64, "max_value": 200_000},
            "max_parallel": {"min_value": 1, "max_value": 1024},
            "temperature": {"min_value": 0, "max_value": 2},
        }

    def validate(self, data):
        def value(name):
            return data.get(name, getattr(self.instance, name, None))

        if value("max_output_tokens") and value("context_tokens"):
            if value("max_output_tokens") >= value("context_tokens"):
                raise serializers.ValidationError(
                    {"max_output_tokens": ["Must be smaller than the context size."]}
                )
        if self.instance is not None and data.get("role", self.instance.role) != self.instance.role:
            raise serializers.ValidationError({"role": ["Register the model again instead."]})
        return data


class AvailableModelSerializer(serializers.ModelSerializer):
    """What a chat user sees in the model selector."""

    supports_reasoning = serializers.SerializerMethodField()
    is_available = serializers.SerializerMethodField()

    class Meta:
        model = RegisteredModel
        fields = [
            "id",
            "display_name",
            "description",
            "is_default",
            "supports_reasoning",
            "is_available",
        ]

    def get_supports_reasoning(self, model) -> bool:
        return bool(model.reasoning)

    def get_is_available(self, model) -> bool:
        return str(model.pk) in self.context["available"]


class DiscoveredModelSerializer(serializers.Serializer):
    provider = serializers.UUIDField()
    provider_name = serializers.CharField()
    engine_name = serializers.CharField()


class ProviderHealthSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    healthy = serializers.BooleanField()
    error = serializers.CharField(allow_blank=True)


class ModelHealthSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    available = serializers.BooleanField()
    running = serializers.IntegerField()
    queued = serializers.IntegerField()


class RegistryStatusSerializer(serializers.Serializer):
    gateway_ok = serializers.BooleanField()
    providers = ProviderHealthSerializer(many=True)
    models = ModelHealthSerializer(many=True)
    unregistered = DiscoveredModelSerializer(many=True)
