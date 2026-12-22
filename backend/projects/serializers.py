from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from access.grants import grants_on, level_of
from access.models import AccessGrant
from accounts.models import User
from knowledge.models import Document, KnowledgeLibrary
from models_registry.models import RegisteredModel

from .models import PROJECT, Project, ProjectActivity, ProjectInstruction


class ProjectSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    level = serializers.SerializerMethodField(help_text="What the person asking may do here.")
    is_shared = serializers.SerializerMethodField()
    default_model = serializers.PrimaryKeyRelatedField(
        queryset=RegisteredModel.objects.filter(is_active=True, role=RegisteredModel.Role.CHAT),
        allow_null=True,
        required=False,
    )

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "description",
            "owner",
            "owner_name",
            "level",
            "is_shared",
            "default_model",
            "reasoning_level",
            "answer_from_sources",
            "use_memory",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["owner"]

    @extend_schema_field(serializers.ChoiceField(choices=AccessGrant.Level.choices))
    def get_level(self, project):
        user = self.context["request"].user
        return level_of(user, project.owner_id, grants_on(PROJECT, project.pk))

    def get_is_shared(self, project) -> bool:
        return grants_on(PROJECT, project.pk).exists()


class ProjectDetailSerializer(ProjectSerializer):
    instructions = serializers.SerializerMethodField(help_text="The newest version.")
    ready_documents = serializers.SerializerMethodField(
        help_text="Documents of the project that the person asking can search now."
    )
    closed_libraries = serializers.SerializerMethodField(
        help_text="Connected libraries that the person asking cannot open."
    )

    class Meta(ProjectSerializer.Meta):
        fields = [
            *ProjectSerializer.Meta.fields,
            "instructions",
            "ready_documents",
            "closed_libraries",
        ]

    def get_instructions(self, project) -> str:
        current = project.instruction
        return current.text if current else ""

    def _libraries(self, project):
        visible = KnowledgeLibrary.objects.visible_to(self.context["request"].user)
        return visible.of_project(project).values("pk")

    def get_ready_documents(self, project) -> int:
        documents = Document.objects.visible_to(self.context["request"].user)
        return documents.filter(
            library__in=self._libraries(project), current_version__isnull=False
        ).count()

    def get_closed_libraries(self, project) -> int:
        linked = project.linked_libraries.filter(deleted_at=None)
        return linked.exclude(pk__in=self._libraries(project)).count()


class InstructionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(
        source="created_by.display_name", default="", read_only=True
    )

    class Meta:
        model = ProjectInstruction
        fields = ["number", "text", "created_by_name", "created_at"]
        read_only_fields = ["number", "created_at"]
        extra_kwargs = {"text": {"max_length": 8000, "required": True}}


class ActivitySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", default="", read_only=True)
    action_text = serializers.CharField(source="get_action_display", read_only=True)

    class Meta:
        model = ProjectActivity
        fields = ["id", "actor_name", "action", "action_text", "subject", "created_at"]
        read_only_fields = fields


class ProjectOwnerSerializer(serializers.ModelSerializer):
    """For administrators: that it exists and whose it is, but not what it contains."""

    owner = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True))
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    owner_is_active = serializers.BooleanField(source="owner.is_active", read_only=True)

    class Meta:
        model = Project
        fields = ["id", "name", "owner", "owner_name", "owner_is_active", "created_at"]
        read_only_fields = ["name", "created_at"]
