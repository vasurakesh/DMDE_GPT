from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from access.serializers import GrantListSerializer

from .models import Skill, SkillExecution, SkillVersion


class FindingSerializer(serializers.Serializer):
    level = serializers.ChoiceField(choices=["info", "warning"])
    path = serializers.CharField()
    text = serializers.CharField()


class SkillFileSerializer(serializers.Serializer):
    path = serializers.CharField()
    size = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=["text", "script", "binary"])


class SkillVersionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(
        source="created_by.display_name", default="", read_only=True
    )
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.display_name", default="", read_only=True
    )

    class Meta:
        model = SkillVersion
        fields = [
            "id",
            "number",
            "origin",
            "status",
            "description",
            "sha256",
            "created_by_name",
            "created_at",
            "reviewed_by_name",
            "reviewed_at",
            "review_note",
        ]
        read_only_fields = fields


class SkillVersionDetailSerializer(SkillVersionSerializer):
    """Everything that a reviewer reads, apart from the content of the other files."""

    skill_name = serializers.CharField(source="skill.name", read_only=True)
    files = SkillFileSerializer(many=True, read_only=True)
    findings = FindingSerializer(many=True, read_only=True)
    metadata = serializers.DictField(child=serializers.CharField(), read_only=True)

    class Meta(SkillVersionSerializer.Meta):
        fields = [
            *SkillVersionSerializer.Meta.fields,
            "skill",
            "skill_name",
            "instructions",
            "license",
            "compatibility",
            "metadata",
            "tools",
            "unknown_tools",
            "files",
            "findings",
        ]
        read_only_fields = fields


class SkillSerializer(serializers.ModelSerializer):
    """The version is the one that the person asking would use, or the newest for its owner."""

    owner_name = serializers.CharField(source="owner.display_name", default="", read_only=True)
    description = serializers.SerializerMethodField()
    inputs = serializers.SerializerMethodField(help_text="What to give it, in a few words.")
    is_mine = serializers.SerializerMethodField()
    is_builtin = serializers.BooleanField(read_only=True)
    is_usable = serializers.SerializerMethodField(help_text="The person asking can use it now.")
    status = serializers.SerializerMethodField(help_text="Of the newest version.")
    has_scripts = serializers.SerializerMethodField()

    class Meta:
        model = Skill
        fields = [
            "id",
            "name",
            "category",
            "description",
            "inputs",
            "owner_name",
            "is_mine",
            "is_builtin",
            "is_enabled",
            "is_usable",
            "status",
            "has_scripts",
            "updated_at",
        ]
        read_only_fields = fields

    def _shown(self, skill) -> SkillVersion | None:
        if not hasattr(skill, "_shown"):
            skill._usable = skill.version_for(self.context["request"].user)
            skill._shown = skill._usable or skill.latest
        return skill._shown

    def get_description(self, skill) -> str:
        return self._shown(skill).description

    def get_inputs(self, skill) -> str:
        return self._shown(skill).metadata.get("inputs", "")

    def get_is_mine(self, skill) -> bool:
        return skill.owner_id == self.context["request"].user.pk

    def get_is_usable(self, skill) -> bool:
        self._shown(skill)
        return skill._usable is not None

    @extend_schema_field(serializers.ChoiceField(choices=SkillVersion.Status.choices))
    def get_status(self, skill):
        return self._newest(skill).status

    def _newest(self, skill) -> SkillVersion:
        """Nobody but its owner learns of a version that was not approved."""
        return skill.latest if self.get_is_mine(skill) else self._shown(skill)

    def get_has_scripts(self, skill) -> bool:
        return bool(self._shown(skill).scripts)


class SkillDetailSerializer(SkillSerializer):
    version = serializers.SerializerMethodField(
        help_text="The one that is used, or the newest for its owner."
    )
    versions = serializers.SerializerMethodField()
    projects = serializers.SerializerMethodField(help_text="Projects that the person can open.")

    class Meta(SkillSerializer.Meta):
        fields = [*SkillSerializer.Meta.fields, "version", "versions", "projects"]
        read_only_fields = fields

    def get_version(self, skill) -> SkillVersionDetailSerializer:
        return SkillVersionDetailSerializer(self._newest(skill)).data

    @extend_schema_field(SkillVersionSerializer(many=True))
    def get_versions(self, skill):
        versions = skill.versions.all()
        if not self.get_is_mine(skill):
            versions = [v for v in versions if v.status == SkillVersion.Status.APPROVED]
        return SkillVersionSerializer(versions, many=True).data

    def get_projects(self, skill) -> list[str]:
        found = skill.projects.all().visible_to(self.context["request"].user)
        return [str(pk) for pk in found.values_list("pk", flat=True)]


class WriteSkillSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=64)
    category = serializers.ChoiceField(choices=Skill.Category.choices)
    description = serializers.CharField(max_length=1024)
    instructions = serializers.CharField(max_length=60_000)
    tools = serializers.ListField(child=serializers.CharField(max_length=40), max_length=30)
    inputs = serializers.CharField(max_length=300, allow_blank=True, default="")
    output = serializers.CharField(max_length=300, allow_blank=True, default="")


class ImportSkillSerializer(serializers.Serializer):
    file = serializers.FileField()
    category = serializers.ChoiceField(
        choices=Skill.Category.choices, required=False, allow_blank=True, default=""
    )


class SkillGrantListSerializer(GrantListSerializer):
    """The level does not matter: whoever is listed may use the skill."""


class EnabledSerializer(serializers.Serializer):
    is_enabled = serializers.BooleanField()


class ReviewSkillSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    sha256 = serializers.CharField(max_length=64, help_text="Of the package that was looked at.")
    note = serializers.CharField(max_length=1000, allow_blank=True, default="")


class FileContentSerializer(serializers.Serializer):
    path = serializers.CharField()
    text = serializers.CharField(help_text="Empty for a file that is not a text.")


class SuggestSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=20_000)


class SkillExecutionSerializer(serializers.ModelSerializer):
    skill = serializers.CharField(source="version.skill.name", read_only=True)
    number = serializers.IntegerField(source="version.number", read_only=True)
    user_name = serializers.CharField(source="user.display_name", default="", read_only=True)

    class Meta:
        model = SkillExecution
        fields = [
            "id",
            "skill",
            "number",
            "user_name",
            "script",
            "outcome",
            "exit_code",
            "duration_ms",
            "created_at",
        ]
        read_only_fields = fields


class PendingSkillSerializer(SkillVersionDetailSerializer):
    owner_name = serializers.CharField(source="skill.owner.display_name", default="")

    class Meta(SkillVersionDetailSerializer.Meta):
        fields = [*SkillVersionDetailSerializer.Meta.fields, "owner_name"]
        read_only_fields = fields
