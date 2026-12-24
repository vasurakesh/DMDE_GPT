from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from access.grants import grants_on
from access.serializers import AccessSerializer
from audit.service import record
from core.exceptions import Conflict
from projects.models import Project

from . import package as packages
from . import service, store
from .models import SKILL, Skill, SkillExecution, SkillVersion
from .serializers import (
    EnabledSerializer,
    FileContentSerializer,
    ImportSkillSerializer,
    PendingSkillSerializer,
    ReviewSkillSerializer,
    SkillDetailSerializer,
    SkillExecutionSerializer,
    SkillGrantListSerializer,
    SkillSerializer,
    SkillVersionDetailSerializer,
    SuggestSerializer,
    WriteSkillSerializer,
)

_USE = ["skills.use"]
_WRITE = ["skills.create"]
_REVIEW = ["skills.review"]


def _skill(request, pk) -> Skill:
    skills = Skill.objects.visible_to(request.user).select_related("owner", "approved")
    return get_object_or_404(skills, pk=pk)


def _valid(form) -> dict:
    form.is_valid(raise_exception=True)
    return form.validated_data


def _detail(request, skill) -> dict:
    return SkillDetailSerializer(skill, context={"request": request}).data


class SkillListView(generics.ListAPIView):
    required_permissions = {"GET": _USE, "POST": _WRITE}
    serializer_class = SkillSerializer
    pagination_class = None  # The composer needs all of the names.

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Skill.objects.none()
        found = Skill.objects.visible_to(self.request.user).select_related("owner", "approved")
        if pk := self.request.query_params.get("project"):
            project = get_object_or_404(Project.objects.visible_to(self.request.user), pk=pk)
            found = found.filter(projects=project)
        return found.prefetch_related("versions").distinct()

    @extend_schema(parameters=[OpenApiParameter("project", OpenApiTypes.UUID)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(request=WriteSkillSerializer, responses={201: SkillDetailSerializer})
    def post(self, request):
        version = service.write(request, None, _valid(WriteSkillSerializer(data=request.data)))
        return Response(_detail(request, version.skill), status=status.HTTP_201_CREATED)


class SkillImportView(APIView):
    required_permissions = {"POST": _WRITE}
    parser_classes = [MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    @extend_schema(
        request={"multipart/form-data": ImportSkillSerializer},
        responses={201: SkillDetailSerializer},
        description="Install a skill from a ZIP file. It cannot run before somebody reviewed it.",
    )
    def post(self, request):
        data = _valid(ImportSkillSerializer(data=request.data))
        if data["file"].size > packages.MAX_PACKAGE:
            raise packages.PackageError("This file is too large for a skill.")
        version = service.install(request, data["file"].read(), category=data["category"])
        return Response(_detail(request, version.skill), status=status.HTTP_201_CREATED)


class SkillSuggestView(APIView):
    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "search"

    @extend_schema(request=SuggestSerializer, responses=SkillSerializer(many=True))
    def post(self, request):
        text = _valid(SuggestSerializer(data=request.data))["text"]
        found = service.suggest(request.user, text)
        return Response(SkillSerializer(found, many=True, context={"request": request}).data)


class SkillDetailView(APIView):
    required_permissions = {"GET": _USE, "PUT": _WRITE, "DELETE": _WRITE}

    @extend_schema(responses=SkillDetailSerializer)
    def get(self, request, pk):
        return Response(_detail(request, _skill(request, pk)))

    @extend_schema(request=WriteSkillSerializer, responses=SkillDetailSerializer)
    def put(self, request, pk):
        form = WriteSkillSerializer(data=request.data)
        skill = _skill(request, pk)
        service.require_owner(request.user, skill)
        service.write(request, skill, _valid(form))
        return Response(_detail(request, _skill(request, pk)))

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        service.delete(request, _skill(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class SkillSubmitView(APIView):
    required_permissions = {"POST": _WRITE}

    @extend_schema(request=None, responses=SkillDetailSerializer)
    def post(self, request, pk):
        service.submit(request, _skill(request, pk))
        return Response(_detail(request, _skill(request, pk)))


class SkillAccessView(APIView):
    required_permissions = {"GET": _WRITE, "PUT": _WRITE}

    def _shown(self, skill) -> dict:
        owner = skill.owner.display_name if skill.owner else "DMDEGPT"
        return AccessSerializer({"owner_name": owner, "grants": grants_on(SKILL, skill.pk)}).data

    @extend_schema(responses=AccessSerializer)
    def get(self, request, pk):
        skill = _skill(request, pk)
        service.require_owner(request.user, skill)
        return Response(self._shown(skill))

    @extend_schema(request=SkillGrantListSerializer, responses=AccessSerializer)
    def put(self, request, pk):
        skill = _skill(request, pk)
        grants = _valid(SkillGrantListSerializer(data=request.data))["grants"]
        service.set_access(request, skill, grants)
        return Response(self._shown(skill))


class SkillProjectView(APIView):
    required_permissions = {"PUT": _USE, "DELETE": _USE}

    def _change(self, request, pk, project, is_in):
        found = get_object_or_404(Project.objects.visible_to(request.user), pk=project)
        service.set_in_project(request, _skill(request, pk), found, is_in)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={204: None})
    def put(self, request, pk, project):
        return self._change(request, pk, project, True)

    @extend_schema(responses={204: None})
    def delete(self, request, pk, project):
        return self._change(request, pk, project, False)


def _own_or_approved(request, skill) -> SkillVersion:
    return skill.latest if skill.owner_id == request.user.pk else skill.approved


def _package_response(request, version) -> HttpResponse:
    try:
        data = store.read_bytes(version)
    except store.Tampered as error:
        raise Conflict(str(error)) from error
    detail = {"name": version.skill.name, "version": version.number}
    record("skills.export", request=request, target=version.skill, detail=detail)
    response = HttpResponse(data, content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{version.skill.name}.zip"'
    return response


class SkillExportView(APIView):
    required_permissions = {"GET": _USE}

    @extend_schema(responses={(200, "application/zip"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        skill = _skill(request, pk)
        return _package_response(request, _own_or_approved(request, skill))


# --- for reviewers


def _file_of(version, path: str) -> dict:
    try:
        package = store.read(version)
    except store.Tampered as error:
        raise Conflict(str(error)) from error
    data = package.files.get(path)
    kind = next((f["kind"] for f in version.files if f["path"] == path), None)
    if data is None or kind is None:
        return {"path": path, "text": ""}
    return {"path": path, "text": "" if kind == "binary" else data.decode(errors="replace")}


_PATH = OpenApiParameter("path", str, required=True)


class SkillFileView(APIView):
    """A file of the version that the person uses, or of the newest one for its owner."""

    required_permissions = {"GET": _USE}

    @extend_schema(parameters=[_PATH], responses=FileContentSerializer)
    def get(self, request, pk):
        skill = _skill(request, pk)
        version = _own_or_approved(request, skill)
        return Response(_file_of(version, request.query_params.get("path", "")))


class AdminSkillListView(generics.ListAPIView):
    """Every skill in the organization, except those that nobody has submitted."""

    required_permissions = {"GET": _REVIEW}
    serializer_class = SkillSerializer

    def get_queryset(self):
        return (
            Skill.objects.filter(deleted_at=None)
            .exclude(approved=None)
            .select_related("owner", "approved")
            .prefetch_related("versions")
        )


class PendingSkillsView(generics.ListAPIView):
    required_permissions = {"GET": _REVIEW}
    serializer_class = PendingSkillSerializer
    queryset = (
        SkillVersion.objects.filter(status=SkillVersion.Status.PENDING, skill__deleted_at=None)
        .select_related("skill__owner", "created_by", "reviewed_by")
        .order_by("created_at")
    )


def _submitted(pk) -> SkillVersion:
    """Drafts are private to their author, also from reviewers."""
    versions = SkillVersion.objects.exclude(status=SkillVersion.Status.DRAFT)
    return get_object_or_404(versions.select_related("skill"), pk=pk, skill__deleted_at=None)


class ReviewSkillView(APIView):
    required_permissions = {"POST": _REVIEW}

    @extend_schema(request=ReviewSkillSerializer, responses=SkillVersionDetailSerializer)
    def post(self, request, pk):
        data = _valid(ReviewSkillSerializer(data=request.data))
        version = service.review(request, _submitted(pk), **data)
        return Response(SkillVersionDetailSerializer(version).data)


class ReviewFileView(APIView):
    required_permissions = {"GET": _REVIEW}

    @extend_schema(parameters=[_PATH], responses=FileContentSerializer)
    def get(self, request, pk):
        return Response(_file_of(_submitted(pk), request.query_params.get("path", "")))


class SkillEnabledView(APIView):
    required_permissions = {"PATCH": _REVIEW}

    @extend_schema(request=EnabledSerializer, responses={204: None})
    def patch(self, request, pk):
        skill = get_object_or_404(Skill, pk=pk, deleted_at=None)
        data = _valid(EnabledSerializer(data=request.data))
        service.set_enabled(request, skill, data["is_enabled"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class SkillExecutionsView(generics.ListAPIView):
    required_permissions = {"GET": _REVIEW}
    serializer_class = SkillExecutionSerializer
    queryset = SkillExecution.objects.select_related("version__skill", "user")
