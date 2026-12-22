from rest_framework import serializers

from accounts.models import User, UserGroup

from .models import AccessGrant


class GrantSerializer(serializers.Serializer):
    principal = serializers.ChoiceField(choices=AccessGrant.Principal.choices)
    user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(is_active=True), allow_null=True, default=None
    )
    group = serializers.PrimaryKeyRelatedField(
        queryset=UserGroup.objects.all(), allow_null=True, default=None
    )
    level = serializers.ChoiceField(choices=AccessGrant.Level.choices)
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


class GrantListSerializer(serializers.Serializer):
    grants = GrantSerializer(many=True)

    def validate_grants(self, grants):
        keys = [(g["principal"], g["user"], g["group"]) for g in grants]
        if len(set(keys)) < len(keys):
            raise serializers.ValidationError("Someone is listed twice.")
        return grants


class AccessSerializer(GrantListSerializer):
    owner_name = serializers.CharField(read_only=True)
