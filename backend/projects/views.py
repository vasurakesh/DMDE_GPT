from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from access.grants import grants_on
from access.serializers import AccessSerializer

from . import service
from .models import PROJECT, Project, ProjectActivity
from .serializers import (
    ActivitySerializer,
    InstructionSerializer,
    ProjectDetailSerializer,
    ProjectOwnerSerializer,
    ProjectSerializer,
)

_READ = ["projects.read"]
_USE = ["projects.use"]
_ADMIN = ["projects.admin"]


def _visible(request):
    return Project.objects.visible_to(request.user).select_related("owner")


def _project(request, pk) -> Project:
    return get_object_or_404(_visible(request), pk=pk)


class ProjectListView(generics.ListCreateAPIView):
    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = ProjectSerializer

    def get_queryset(self):
        projects = _visible(self.request)
        if search := self.request.query_params.get("search", "").strip():
            projects = projects.filter(name__icontains=search)
        return projects.order_by("name", "id")

    @extend_schema(parameters=[OpenApiParameter("search", str)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def perform_create(self, serializer):
        service.create(self.request, serializer)


class ProjectDetailView(generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _READ, "PATCH": _USE, "DELETE": _USE}
    serializer_class = ProjectDetailSerializer
    http_method_names = ["get", "patch", "delete", "options"]

    def get_queryset(self):
        return _visible(self.request)

    def perform_update(self, serializer):
        service.update(self.request, serializer)

    def perform_destroy(self, instance):
        service.delete(self.request, instance)


class MembersView(APIView):
    """Every member sees who else is one. Only managers change it."""

    required_permissions = {"GET": _READ, "PUT": _USE}

    def _answer(self, project):
        rows = {"owner_name": project.owner.display_name, "grants": grants_on(PROJECT, project.pk)}
        return Response(AccessSerializer(rows).data)

    @extend_schema(responses=AccessSerializer)
    def get(self, request, pk):
        return self._answer(_project(request, pk))

    @extend_schema(request=AccessSerializer, responses=AccessSerializer)
    def put(self, request, pk):
        project = _project(request, pk)
        service.require(request.user, project, service.Level.MANAGE)
        form = AccessSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        service.set_members(request, project, form.validated_data["grants"])
        return self._answer(project)


class LeaveView(APIView):
    required_permissions = {"POST": _READ}

    @extend_schema(request=None, responses={204: None})
    def post(self, request, pk):
        service.leave(request, _project(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class InstructionsView(generics.ListAPIView):
    """Every version of the instructions, newest first."""

    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = InstructionSerializer

    def get_queryset(self):
        project = _project(self.request, self.kwargs["pk"])
        return project.instructions.select_related("created_by")

    @extend_schema(request=InstructionSerializer, responses={201: InstructionSerializer})
    def post(self, request, pk):
        project = _project(request, pk)
        service.require(request.user, project, service.Level.MANAGE)
        form = InstructionSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        made = service.set_instructions(request, project, form.validated_data["text"])
        return Response(InstructionSerializer(made).data, status=status.HTTP_201_CREATED)


class ActivityView(generics.ListAPIView):
    required_permissions = {"GET": _READ}
    serializer_class = ActivitySerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ProjectActivity.objects.none()
        return _project(self.request, self.kwargs["pk"]).activities.select_related("actor")


# --- administration


class ProjectOwnersView(generics.ListAPIView):
    required_permissions = {"GET": _ADMIN}
    serializer_class = ProjectOwnerSerializer
    queryset = Project.objects.filter(deleted_at=None).select_related("owner").order_by("name")


class ProjectOwnerView(APIView):
    """Give a project to someone else, for example when its owner has left."""

    required_permissions = {"PATCH": _ADMIN}

    @extend_schema(request=ProjectOwnerSerializer, responses=ProjectOwnerSerializer)
    def patch(self, request, pk):
        project = get_object_or_404(Project, pk=pk, deleted_at=None)
        form = ProjectOwnerSerializer(project, data=request.data)
        form.is_valid(raise_exception=True)
        service.set_owner(request, project, form.validated_data["owner"])
        return Response(ProjectOwnerSerializer(project).data)
