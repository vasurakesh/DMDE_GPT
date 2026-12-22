from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from chat.serializers import readable_documents
from core.ids import as_uuid
from projects.models import Project

from . import service
from .models import Memory, Note
from .serializers import MemorySerializer, NoteBriefSerializer, NoteSerializer

_READ = ["chat.read"]
_USE = ["chat.use"]
_PROJECT = OpenApiParameter("project", OpenApiTypes.UUID)


def _project(request) -> Project | None:
    if pk := request.query_params.get("project"):
        return get_object_or_404(Project.objects.visible_to(request.user), pk=as_uuid(pk))
    return None


class MemoryListView(generics.ListCreateAPIView):
    """What answers know: one's own memories, those of a project, or those for everyone."""

    required_permissions = {"GET": _READ, "POST": _USE, "DELETE": _USE}
    serializer_class = MemorySerializer
    pagination_class = None  # service.MAX_MEMORIES keeps the list short.

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Memory.objects.none()
        scope = self.request.query_params.get("scope", Memory.Scope.USER)
        project = _project(self.request)
        if scope not in Memory.Scope.values or (scope == Memory.Scope.PROJECT) != bool(project):
            raise ValidationError({"scope": ["Choose user, organization, or project with its id."]})
        memories = Memory.objects.visible_to(self.request.user).filter(scope=scope)
        if project:
            memories = memories.filter(project=project)
        return memories.select_related("created_by", "source_message__conversation")

    @extend_schema(parameters=[OpenApiParameter("scope", str, enum=Memory.Scope.values), _PROJECT])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.instance = service.add_memory(self.request, **serializer.validated_data)

    @extend_schema(
        operation_id="memories_forget",
        description="Forget everything about oneself.",
        responses={204: None},
    )
    def delete(self, request):
        service.forget_everything(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MemoryDetailView(generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _READ, "PATCH": _USE, "DELETE": _USE}
    serializer_class = MemorySerializer
    http_method_names = ["get", "patch", "delete", "options"]

    def get_queryset(self):
        return Memory.objects.visible_to(self.request.user).select_related(
            "created_by", "source_message__conversation"
        )

    def perform_update(self, serializer):
        service.change_memory(self.request, serializer.instance, **serializer.validated_data)

    def perform_destroy(self, instance):
        service.delete_memory(self.request, instance)


class NoteListView(generics.ListAPIView):
    """The notes of a project, or one's own that belong to none."""

    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = NoteBriefSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Note.objects.none()
        notes = Note.objects.visible_to(self.request.user).filter(project=_project(self.request))
        if search := self.request.query_params.get("search", "").strip():
            notes = notes.filter(Q(title__icontains=search) | Q(body__icontains=search))
        return notes.select_related("author").order_by("-updated_at")

    @extend_schema(parameters=[OpenApiParameter("search", str), _PROJECT])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(request=NoteSerializer, responses={201: NoteSerializer})
    def post(self, request):
        form = NoteSerializer(data=request.data, context={"request": request})
        form.is_valid(raise_exception=True)
        note = service.add_note(request, **{"body": ""} | form.validated_data)
        return Response(_shown(request, note), status=status.HTTP_201_CREATED)


def _shown(request, note) -> dict:
    context = {"request": request, "readable": readable_documents(request.user, note.citations)}
    return NoteSerializer(note, context=context).data


class NoteDetailView(generics.GenericAPIView):
    required_permissions = {"GET": _READ, "PATCH": _USE, "DELETE": _USE}
    serializer_class = NoteSerializer

    def _note(self) -> Note:
        notes = Note.objects.visible_to(self.request.user)
        return get_object_or_404(
            notes.select_related("author", "changed_by", "project"), pk=self.kwargs["pk"]
        )

    def get(self, request, pk):
        return Response(_shown(request, self._note()))

    def patch(self, request, pk):
        note = self._note()
        form = NoteSerializer(note, data=request.data, partial=True, context={"request": request})
        form.is_valid(raise_exception=True)
        return Response(_shown(request, service.change_note(request, note, **form.validated_data)))

    def delete(self, request, pk):
        service.delete_note(request, self._note())
        return Response(status=status.HTTP_204_NO_CONTENT)
