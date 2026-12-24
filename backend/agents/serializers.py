from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from access.models import AccessGrant
from accounts.serializers import REASONING_CHOICES
from artifacts.models import Artifact
from chat.serializers import SourcesSerializer
from core.fields import VisibleProjectField

from . import research
from .analysis import ANALYSES, MAX_DOCUMENTS
from .engine import family
from .models import Agent, Approval, Run, Step, Workflow
from .tools import TOOLS, Effect

_SHOW_OUTPUT = {"calculate", "analyze_table", "run_script"}


class ToolSerializer(serializers.Serializer):
    name = serializers.CharField()
    title = serializers.CharField()
    description = serializers.CharField()
    effect = serializers.ChoiceField(choices=[e.value for e in Effect], source="effect.value")


class AgentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Agent
        fields = ["id", "code", "name", "description"]
        read_only_fields = fields


class AdminAgentSerializer(serializers.ModelSerializer):
    code = serializers.SlugField(max_length=40, required=False)

    class Meta:
        model = Agent
        fields = [
            "id",
            "code",
            "name",
            "description",
            "instructions",
            "tools",
            "max_steps",
            "is_enabled",
            "is_builtin",
            "is_changed",
        ]
        read_only_fields = ["is_builtin", "is_changed"]
        extra_kwargs = {"instructions": {"max_length": 20_000}}

    def validate_tools(self, tools):
        for name in tools:
            if name not in TOOLS:
                raise serializers.ValidationError(f"There is no tool “{name}”.")
        return list(dict.fromkeys(tools))

    def validate(self, data):
        if self.instance is None:
            if not data.get("code"):
                raise serializers.ValidationError({"code": ["This is needed."]})
            if Agent.objects.filter(code=data["code"]).exists():
                raise serializers.ValidationError({"code": ["There is one with this name."]})
        elif data.pop("code", self.instance.code) != self.instance.code:
            raise serializers.ValidationError({"code": ["This cannot change."]})
        return data


class MadeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Artifact
        fields = ["id", "title", "kind"]
        read_only_fields = fields


class ApprovalSerializer(serializers.ModelSerializer):
    run = serializers.UUIDField(source="step.run_id", read_only=True)
    run_title = serializers.CharField(source="step.run.title", read_only=True)
    tool = serializers.CharField(source="step.tool", read_only=True)

    class Meta:
        model = Approval
        fields = [
            "id",
            "run",
            "run_title",
            "tool",
            "question",
            "preview",
            "digest",
            "decision",
            "expires_at",
            "created_at",
        ]
        read_only_fields = fields


class StepSerializer(serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    detail = serializers.SerializerMethodField(help_text="What it was about, in one line.")
    output = serializers.SerializerMethodField(help_text="Figures, or why it did not work.")
    documents = serializers.SerializerMethodField()
    artifact = serializers.SerializerMethodField()

    class Meta:
        model = Step
        fields = [
            "number",
            "tool",
            "title",
            "reason",
            "detail",
            "status",
            "output",
            "documents",
            "artifact",
            "created_at",
            "finished_at",
        ]
        read_only_fields = fields

    def get_title(self, step) -> str:
        if step.tool == "ask_person":
            return "Asked you"
        tool = TOOLS.get(step.tool)
        return tool.title if tool else f"“{step.tool}”"

    def get_detail(self, step) -> str:
        names = ("query", "question", "expression", "name", "path", "title", "request")
        found = next((step.arguments[n] for n in names if step.arguments.get(n)), "")
        return " ".join(str(found).split())[:200]

    def get_output(self, step) -> str:
        """Not what it read in documents: those can be closed to this person by now."""
        if step.status == Step.Status.DONE and step.tool not in _SHOW_OUTPUT:
            return ""
        return step.output[:4000]

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_documents(self, step):
        readable = self.context["readable"]
        return [d for d in step.data.get("documents", []) if d["id"] in readable]

    @extend_schema_field(MadeSerializer(allow_null=True))
    def get_artifact(self, step):
        return step.data.get("artifact")


class RunBriefSerializer(serializers.ModelSerializer):
    agent_name = serializers.CharField(source="agent.name", default="", read_only=True)
    project_name = serializers.CharField(source="project.name", default=None, read_only=True)
    conversation = serializers.UUIDField(
        source="message.conversation_id", default=None, read_only=True, allow_null=True
    )
    confidence = serializers.SerializerMethodField(help_text="Of one question of a research.")

    class Meta:
        model = Run
        fields = [
            "id",
            "kind",
            "title",
            "status",
            "waiting_for",
            "step_text",
            "error",
            "agent_name",
            "project",
            "project_name",
            "workflow",
            "conversation",
            "parent_key",
            "confidence",
            "created_at",
            "finished_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.ChoiceField(choices=["", "none", "low", "medium", "high"]))
    def get_confidence(self, run):
        return run.state.get("confidence", "")


class NodeStateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["done", "skipped", "active"])
    branch = serializers.CharField(allow_blank=True)
    text = serializers.CharField(allow_blank=True)


class RunSerializer(RunBriefSerializer):
    """Everything that the page of a run shows. It is asked for again while the run is active."""

    model_name = serializers.CharField(source="model.display_name", default="", read_only=True)
    skill_name = serializers.CharField(source="skill.skill.name", default="", read_only=True)
    artifact = MadeSerializer(read_only=True, allow_null=True)
    steps = StepSerializer(many=True, read_only=True)
    parts = serializers.SerializerMethodField()
    approvals = serializers.SerializerMethodField(help_text="Open questions, also of its parts.")
    questions = serializers.SerializerMethodField(help_text="The plan of a research.")
    contradictions = serializers.SerializerMethodField()
    gaps = serializers.SerializerMethodField()
    options = serializers.SerializerMethodField()
    nodes = serializers.SerializerMethodField(help_text="How far the steps of a workflow are.")
    graph = serializers.SerializerMethodField(help_text="The workflow as it was at the start.")

    class Meta(RunBriefSerializer.Meta):
        fields = [
            *RunBriefSerializer.Meta.fields,
            "goal",
            "partial",
            "result",
            "model_name",
            "skill_name",
            "artifact",
            "steps",
            "parts",
            "approvals",
            "questions",
            "contradictions",
            "gaps",
            "options",
            "nodes",
            "graph",
        ]
        read_only_fields = fields

    @extend_schema_field(RunBriefSerializer(many=True))
    def get_parts(self, run):
        parts = run.parts.select_related("agent", "project", "message").order_by("created_at")
        return RunBriefSerializer(parts, many=True).data

    @extend_schema_field(ApprovalSerializer(many=True))
    def get_approvals(self, run):
        if run.status not in Run.ACTIVE:
            return []
        found = Approval.objects.filter(
            step__run__in=family(run), decision=Approval.Decision.PENDING
        ).select_related("step__run")
        return ApprovalSerializer(found, many=True).data

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_questions(self, run):
        return run.state.get("questions", [])

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_contradictions(self, run):
        return run.state.get("contradictions", [])

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_gaps(self, run):
        return run.state.get("gaps", [])

    @extend_schema_field(serializers.DictField())
    def get_options(self, run):
        return {k: v for k, v in run.options.items() if k in {"mode", "depth", "analysis"}}

    @extend_schema_field(serializers.DictField(child=NodeStateSerializer()))
    def get_nodes(self, run):
        if run.kind != Run.Kind.WORKFLOW:
            return {}
        made = {}
        for name, about in run.state.get("done", {}).items():
            status = "skipped" if about.get("skipped") else "done"
            text = about["text"][:2000]
            made[name] = {"status": status, "branch": about.get("branch", ""), "text": text}
        for part in run.parts.filter(status__in=Run.ACTIVE):
            made.setdefault(part.parent_key, {"status": "active", "branch": "", "text": ""})
        for step in run.steps.filter(status=Step.Status.ASKING):
            made.setdefault(step.data["node"], {"status": "active", "branch": "", "text": ""})
        return made

    @extend_schema_field(serializers.DictField(allow_null=True))
    def get_graph(self, run):
        return run.options.get("graph")


class DecideSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    digest = serializers.CharField(max_length=64, help_text="Of the question that was shown.")


class PlanSerializer(serializers.Serializer):
    questions = serializers.ListField(
        child=serializers.CharField(max_length=400), min_length=1, max_length=10
    )


class StartSerializer(serializers.Serializer):
    project = VisibleProjectField(required=False, allow_null=True, default=None)
    model = serializers.UUIDField(required=False, allow_null=True, default=None)
    reasoning_level = serializers.ChoiceField(choices=REASONING_CHOICES, default="auto")


class ResearchSerializer(StartSerializer):
    question = serializers.CharField(max_length=8000)
    sources = SourcesSerializer(required=False, allow_null=True, default=None)
    mode = serializers.ChoiceField(
        choices=[*research.MODES, "both"],
        default="internal",
        help_text="internal leaves out libraries of imported material, imported all others.",
    )
    depth = serializers.ChoiceField(choices=list(research.DEPTHS), default="standard")
    review_plan = serializers.BooleanField(default=True)


class AnalysisKindSerializer(serializers.Serializer):
    code = serializers.CharField()
    title = serializers.CharField()
    about = serializers.CharField()


class AnalysisSerializer(StartSerializer):
    analysis = serializers.ChoiceField(choices=list(ANALYSES))
    documents = serializers.ListField(
        child=serializers.UUIDField(),
        min_length=1,
        max_length=MAX_DOCUMENTS,
        help_text="For requirements, the first one is the one that contains them.",
    )
    wish = serializers.CharField(max_length=2000, allow_blank=True, default="")

    def validate_documents(self, documents):
        return list(dict.fromkeys(documents))


class NotebookSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)


class NotebookMadeSerializer(serializers.Serializer):
    library = serializers.UUIDField()
    documents = serializers.IntegerField()


class WorkflowBriefSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    project_name = serializers.CharField(source="project.name", default=None, read_only=True)

    class Meta:
        model = Workflow
        fields = [
            "id",
            "name",
            "description",
            "owner_name",
            "project",
            "project_name",
            "updated_at",
        ]
        read_only_fields = fields


class WorkflowSerializer(WorkflowBriefSerializer):
    graph = serializers.DictField()
    can_edit = serializers.SerializerMethodField()

    class Meta(WorkflowBriefSerializer.Meta):
        fields = [*WorkflowBriefSerializer.Meta.fields, "graph", "revision", "can_edit"]
        read_only_fields = fields

    def get_can_edit(self, workflow) -> bool:
        user = self.context["request"].user
        editable = Workflow.objects.visible_to(user, AccessGrant.Level.EDIT)
        return editable.filter(pk=workflow.pk).exists()


class SaveWorkflowSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    description = serializers.CharField(max_length=500, allow_blank=True, default="")
    project = VisibleProjectField(required=False, allow_null=True, default=None)
    graph = serializers.DictField()
    revision = serializers.IntegerField(
        required=False, help_text="The one that the change began from."
    )


class StartWorkflowSerializer(serializers.Serializer):
    values = serializers.DictField(child=serializers.CharField(max_length=50_000, allow_blank=True))
    sources = SourcesSerializer(required=False, allow_null=True, default=None)
    model = serializers.UUIDField(required=False, allow_null=True, default=None)


class SandboxSerializer(serializers.Serializer):
    is_set_up = serializers.BooleanField()
    healthy = serializers.BooleanField()
    detail = serializers.CharField(allow_blank=True)
