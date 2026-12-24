from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from audit.service import record
from core.exceptions import Conflict
from core.ids import as_uuid
from knowledge.models import Document

from . import engine, research, sandbox, service
from .analysis import ANALYSES
from .models import Agent, Approval, Run, Workflow
from .serializers import (
    AdminAgentSerializer,
    AgentSerializer,
    AnalysisKindSerializer,
    AnalysisSerializer,
    ApprovalSerializer,
    DecideSerializer,
    NotebookMadeSerializer,
    NotebookSerializer,
    PlanSerializer,
    ResearchSerializer,
    RunBriefSerializer,
    RunSerializer,
    SandboxSerializer,
    SaveWorkflowSerializer,
    StartWorkflowSerializer,
    ToolSerializer,
    WorkflowBriefSerializer,
    WorkflowSerializer,
)
from .tools import TOOLS

_USE = ["agents.use"]
_MANAGE = ["agents.manage"]


def _valid(form) -> dict:
    form.is_valid(raise_exception=True)
    return form.validated_data


class AgentListView(generics.ListAPIView):
    required_permissions = {"GET": _USE}
    serializer_class = AgentSerializer
    pagination_class = None
    queryset = Agent.objects.filter(is_enabled=True)


class ToolListView(APIView):
    """What agents and skills can ask for."""

    required_permissions = {"GET": []}

    @extend_schema(responses=ToolSerializer(many=True))
    def get(self, request):
        return Response(ToolSerializer(TOOLS.values(), many=True).data)


class AdminAgentListView(generics.ListCreateAPIView):
    required_permissions = {"GET": _MANAGE, "POST": _MANAGE}
    serializer_class = AdminAgentSerializer
    pagination_class = None
    queryset = Agent.objects.all()

    def perform_create(self, serializer):
        agent = serializer.save(is_changed=True)
        detail = {"code": agent.code, "tools": agent.tools}
        record("agents.create", request=self.request, target=agent, detail=detail)


class AdminAgentView(generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _MANAGE, "PATCH": _MANAGE, "DELETE": _MANAGE}
    serializer_class = AdminAgentSerializer
    http_method_names = ["get", "patch", "delete", "options"]
    queryset = Agent.objects.all()

    def perform_update(self, serializer):
        fields = sorted(serializer.validated_data)
        # Turning one off does not keep it from getting better with an update.
        changed = serializer.instance.is_changed or bool(set(fields) - {"is_enabled"})
        agent = serializer.save(is_changed=changed)
        detail = {"code": agent.code, "fields": fields, "tools": agent.tools}
        record("agents.change", request=self.request, target=agent, detail=detail)

    def perform_destroy(self, instance):
        if instance.is_builtin:
            raise Conflict("This agent comes with DMDEGPT. You can turn it off.")
        detail = {"code": instance.code}
        record("agents.delete", request=self.request, target=instance, detail=detail)
        instance.delete()


class SandboxView(APIView):
    required_permissions = {"GET": _MANAGE}

    @extend_schema(responses=SandboxSerializer)
    def get(self, request):
        about = {"is_set_up": sandbox.is_set_up(), "healthy": False, "detail": ""}
        try:
            about |= {"healthy": True, "detail": sandbox.health()["runtime"]}
        except sandbox.SandboxUnavailable as error:
            about["detail"] = str(error)
        return Response(SandboxSerializer(about).data)


# --- runs


def _run(request, pk) -> Run:
    runs = Run.objects.visible_to(request.user)
    return get_object_or_404(
        runs.select_related("agent", "project", "model", "skill__skill", "artifact", "message"),
        pk=pk,
    )


def _shown(request, run) -> dict:
    named = {
        document["id"]
        for data in run.steps.values_list("data", flat=True)
        for document in data.get("documents", [])
    }
    readable = Document.objects.visible_to(request.user).filter(pk__in=named)
    context = {"request": request}
    context["readable"] = {str(pk) for pk in readable.values_list("pk", flat=True)}
    return RunSerializer(run, context=context).data


class RunListView(generics.ListAPIView):
    """One's own runs, newest first. Parts are shown with the run that they belong to."""

    required_permissions = {"GET": _USE}
    serializer_class = RunBriefSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Run.objects.none()
        asked = self.request.query_params
        runs = Run.objects.visible_to(self.request.user).filter(parent=None)
        if kinds := [k for k in asked.get("kind", "").split(",") if k]:
            runs = runs.filter(kind__in=kinds)
        if asked.get("active") == "true":
            runs = runs.filter(status__in=Run.ACTIVE)
        for name in ("project", "workflow"):
            if pk := asked.get(name):
                runs = runs.filter(**{name: as_uuid(pk)})
        return runs.select_related("agent", "project", "message").defer("result", "partial")

    @extend_schema(
        parameters=[
            OpenApiParameter("kind", str, description="One or more, separated by commas."),
            OpenApiParameter("active", bool),
            OpenApiParameter("project", OpenApiTypes.UUID),
            OpenApiParameter("workflow", OpenApiTypes.UUID),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class RunView(APIView):
    required_permissions = {"GET": _USE, "DELETE": _USE}

    @extend_schema(responses=RunSerializer)
    def get(self, request, pk):
        return Response(_shown(request, _run(request, pk)))

    @extend_schema(
        responses={204: None}, description="Forget a run. What it made stays where it is."
    )
    def delete(self, request, pk):
        run = _run(request, pk)
        if run.status in Run.ACTIVE or run.message_id or run.parent_id:
            raise Conflict("Only finished work outside of a chat can be removed.")
        record("agents.remove", request=request, target=run)
        run.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RunCancelView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=None, responses=RunSerializer)
    def post(self, request, pk):
        run = _run(request, pk)
        engine.cancel(run, request)
        return Response(_shown(request, _run(request, pk)))


class RunRetryView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=None, responses=RunSerializer)
    def post(self, request, pk):
        engine.retry(_run(request, pk), request)
        return Response(_shown(request, _run(request, pk)))


class RunPlanView(APIView):
    """Confirm the plan of a research, with or without changes."""

    required_permissions = {"POST": _USE}

    @extend_schema(request=PlanSerializer, responses=RunSerializer)
    def post(self, request, pk):
        run = _run(request, pk)
        asked = _valid(PlanSerializer(data=request.data))["questions"]
        engine.confirm_plan(run, research.clean_questions(asked), request)
        return Response(_shown(request, _run(request, pk)))


class RunNotebookView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=NotebookSerializer, responses={201: NotebookMadeSerializer})
    def post(self, request, pk):
        run = _run(request, pk)
        name = _valid(NotebookSerializer(data=request.data))["name"]
        library, count = service.make_notebook(request, run, name)
        made = {"library": library.pk, "documents": count}
        return Response(NotebookMadeSerializer(made).data, status=status.HTTP_201_CREATED)


class ApprovalListView(generics.ListAPIView):
    """What waits for the person who asks."""

    required_permissions = {"GET": _USE}
    serializer_class = ApprovalSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Approval.objects.none()
        return _approvals(self.request.user).filter(
            decision=Approval.Decision.PENDING, step__run__status__in=Run.ACTIVE
        )[:100]


def _approvals(user):
    runs = Run.objects.visible_to(user).values("pk")
    return Approval.objects.filter(step__run__in=runs).select_related("step__run")


class ApprovalDecideView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=DecideSerializer, responses=ApprovalSerializer)
    def post(self, request, pk):
        approval = get_object_or_404(_approvals(request.user), pk=pk)
        asked = _valid(DecideSerializer(data=request.data))
        made = engine.decide(request.user, approval, request=request, **asked)
        return Response(ApprovalSerializer(made).data)


# --- research and analyses


class _StartView(APIView):
    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "generate"

    def _started(self, request, run):
        return Response(_shown(request, run), status=status.HTTP_201_CREATED)


class ResearchView(_StartView):
    @extend_schema(request=ResearchSerializer, responses={201: RunSerializer})
    def post(self, request):
        form = ResearchSerializer(data=request.data, context={"request": request})
        return self._started(request, service.start_research(request, _valid(form)))


class AnalysisView(_StartView):
    required_permissions = {"GET": _USE, "POST": _USE}

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    @extend_schema(responses=AnalysisKindSerializer(many=True))
    def get(self, request):
        kinds = [{"code": c, "title": a.title, "about": a.about} for c, a in ANALYSES.items()]
        return Response(AnalysisKindSerializer(kinds, many=True).data)

    @extend_schema(request=AnalysisSerializer, responses={201: RunSerializer})
    def post(self, request):
        form = AnalysisSerializer(data=request.data, context={"request": request})
        return self._started(request, service.start_analysis(request, _valid(form)))


# --- workflows


def _workflow(request, pk) -> Workflow:
    found = Workflow.objects.visible_to(request.user).select_related("owner", "project")
    return get_object_or_404(found, pk=pk)


def _saved(request, workflow) -> dict:
    return WorkflowSerializer(workflow, context={"request": request}).data


class WorkflowListView(generics.ListAPIView):
    required_permissions = {"GET": _USE, "POST": _USE}
    serializer_class = WorkflowBriefSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Workflow.objects.none()
        found = Workflow.objects.visible_to(self.request.user)
        if pk := self.request.query_params.get("project"):
            found = found.filter(project=as_uuid(pk))
        return found.select_related("owner", "project").defer("graph")

    @extend_schema(parameters=[OpenApiParameter("project", OpenApiTypes.UUID)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(request=SaveWorkflowSerializer, responses={201: WorkflowSerializer})
    def post(self, request):
        form = SaveWorkflowSerializer(data=request.data, context={"request": request})
        workflow = service.save_workflow(request, None, _valid(form))
        return Response(_saved(request, workflow), status=status.HTTP_201_CREATED)


class WorkflowView(APIView):
    required_permissions = {"GET": _USE, "PUT": _USE, "DELETE": _USE}

    @extend_schema(responses=WorkflowSerializer)
    def get(self, request, pk):
        return Response(_saved(request, _workflow(request, pk)))

    @extend_schema(request=SaveWorkflowSerializer, responses=WorkflowSerializer)
    def put(self, request, pk):
        workflow = _workflow(request, pk)
        form = SaveWorkflowSerializer(data=request.data, context={"request": request})
        return Response(_saved(request, service.save_workflow(request, workflow, _valid(form))))

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        service.delete_workflow(request, _workflow(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkflowStartView(_StartView):
    @extend_schema(request=StartWorkflowSerializer, responses={201: RunSerializer})
    def post(self, request, pk):
        workflow = _workflow(request, pk)
        asked = _valid(StartWorkflowSerializer(data=request.data))
        return self._started(request, service.start_workflow(request, workflow, asked))
