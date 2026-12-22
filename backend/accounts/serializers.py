from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from access.models import Role
from models_registry.models import ReasoningLevel

from .models import LoginEvent, User, UserGroup, UserSession

REASONING_CHOICES = [("auto", "Auto"), *ReasoningLevel.choices]


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SlugRelatedField(slug_field="code", many=True, read_only=True)

    class Meta:
        model = Role
        fields = ["code", "name", "permissions"]


class PreferencesSerializer(serializers.Serializer):
    custom_instructions = serializers.CharField(
        max_length=4000, allow_blank=True, default="", help_text="Added to every conversation."
    )
    default_model = serializers.UUIDField(allow_null=True, default=None)
    reasoning_level = serializers.ChoiceField(choices=REASONING_CHOICES, default="auto")
    use_memory = serializers.BooleanField(
        default=True, help_text="Answers use what the person has saved about themselves."
    )


class MeSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()
    roles = serializers.SlugRelatedField(slug_field="name", many=True, read_only=True)
    preferences = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "display_name",
            "email",
            "must_change_password",
            "roles",
            "permissions",
            "preferences",
        ]

    def get_permissions(self, user) -> list[str]:
        return sorted(user.permission_codes)

    @extend_schema_field(PreferencesSerializer)
    def get_preferences(self, user):
        return PreferencesSerializer(
            {
                "custom_instructions": "",
                "default_model": None,
                "reasoning_level": "auto",
                "use_memory": True,
            }
            | user.preferences
        ).data


class SessionStateSerializer(serializers.Serializer):
    user = MeSerializer(allow_null=True)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(max_length=256, trim_whitespace=False)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=256, trim_whitespace=False)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


class UserSessionSerializer(serializers.ModelSerializer):
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = UserSession
        fields = ["id", "ip_address", "user_agent", "created_at", "last_seen_at", "is_current"]

    def get_is_current(self, session) -> bool:
        return session.session_key == self.context["request"].session.session_key


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SlugRelatedField(
        slug_field="code", many=True, queryset=Role.objects.all(), allow_empty=False
    )
    password = serializers.CharField(
        write_only=True, required=False, max_length=256, trim_whitespace=False
    )

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "display_name",
            "email",
            "is_active",
            "roles",
            "password",
            "is_locked",
            "must_change_password",
            "last_login",
            "created_at",
        ]
        read_only_fields = ["is_locked", "must_change_password", "last_login", "created_at"]
        extra_kwargs = {"is_locked": {"read_only": True}}

    def validate_username(self, value):
        clash = User.objects.filter(username__iexact=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("This username is already taken.")
        return value

    def validate_roles(self, roles):
        return [role.code for role in roles]

    def validate(self, data):
        if self.instance is None and not data.get("password"):
            raise serializers.ValidationError({"password": ["Set a first password."]})
        return data


class LoginEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoginEvent
        fields = ["id", "created_at", "username", "ip_address", "user_agent", "result"]


class GroupMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "display_name"]


class GroupSerializer(serializers.ModelSerializer):
    member_ids = serializers.PrimaryKeyRelatedField(
        source="members", queryset=User.objects.all(), many=True, write_only=True, required=False
    )
    members = GroupMemberSerializer(many=True, read_only=True)

    class Meta:
        model = UserGroup
        fields = ["id", "name", "description", "members", "member_ids"]

    def validate_name(self, name):
        same = UserGroup.objects.filter(name__iexact=name)
        if self.instance is not None:
            same = same.exclude(pk=self.instance.pk)
        if same.exists():
            raise serializers.ValidationError("There is already a group with this name.")
        return name
