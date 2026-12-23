from pathlib import Path

from django.conf import settings
from django.db.models import Prefetch
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from access.models import AccessGrant
from audit.service import record
from chat.models import Conversation, Message
from chat.service import check_sources, choose_model
from core.ids import as_uuid, uuid7
from knowledge.models import Document
from projects.models import Project
from projects.service import require

from . import converter, jobs, service, slides, store
from .content import ContentParser, hide_sources
from .models import Artifact, ArtifactComment, ArtifactFile, ArtifactVersion, StudioJob
from .serializers import (
    ArtifactBriefSerializer,
    ArtifactFileSerializer,
    ArtifactSerializer,
    ArtifactVersionContentSerializer,
    ArtifactVersionSerializer,
    AssistSerializer,
    ChangeArtifactSerializer,
    ChangeCommentSerializer,
    CommentSerializer,
    ExportSerializer,
    GenerateArtifactSerializer,
    ImageUploadSerializer,
    ImportSerializer,
    NameVersionSerializer,
    NewArtifactSerializer,
    NewCommentSerializer,
    ReplySerializer,
    RestoreSerializer,
    SavedSerializer,
    SaveSerializer,
    SlideOptionsSerializer,
    StudioJobSerializer,
)

_READ = ["artifacts.read"]
_USE = ["artifacts.use"]
Level = AccessGrant.Level


def _artifact(request, pk) -> Artifact:
    artifacts = Artifact.objects.visible_to(request.user)
    return get_object_or_404(artifacts.select_related("owner", "project", "changed_by"), pk=pk)


def _content(request, artifact, content) -> dict:
    """The content for this person: a quote from a document only if they may open it."""
    if artifact.kind not in {Artifact.Kind.CARDS, Artifact.Kind.QUIZ}:
        return content

    def may_read(documents):
        found = Document.objects.visible_to(request.user).filter(pk__in=documents)
        return {str(pk) for pk in found.values_list("pk", flat=True)}

    return hide_sources(content, may_read)


def _shown(request, artifact) -> dict:
    may_use = "artifacts.use" in request.user.permission_codes
    editable = Artifact.objects.visible_to(request.user, Level.EDIT).filter(pk=artifact.pk)
    artifact.content = _content(request, artifact, artifact.content)
    context = {"request": request, "can_edit": may_use and editable.exists()}
    return ArtifactSerializer(artifact, context=context).data


def _valid(form):
    form.is_valid(raise_exception=True)
    return form.validated_data


class ArtifactListView(generics.ListAPIView):
    """Everything that a person made or can open in their projects, newest first."""

    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = ArtifactBriefSerializer
    parser_classes = [ContentParser]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Artifact.objects.none()
        asked = self.request.query_params
        artifacts = Artifact.objects.visible_to(self.request.user)
        if pk := asked.get("project"):
            project = get_object_or_404(
                Project.objects.visible_to(self.request.user), pk=as_uuid(pk)
            )
            artifacts = artifacts.filter(project=project)
        if kinds := [k for k in asked.get("kind", "").split(",") if k]:
            artifacts = artifacts.filter(kind__in=kinds)
        if search := asked.get("search", "").strip():
            artifacts = artifacts.filter(title__icontains=search)
        return artifacts.defer("content").select_related("owner", "project")

    @extend_schema(
        parameters=[
            OpenApiParameter("kind", str, description="One or more, separated by commas."),
            OpenApiParameter("project", OpenApiTypes.UUID),
            OpenApiParameter("search", str),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(request=NewArtifactSerializer, responses={201: ArtifactSerializer})
    def post(self, request):
        data = _valid(NewArtifactSerializer(data=request.data, context={"request": request}))
        message = None
        if pk := data.get("message"):
            chats = Conversation.objects.visible_to(request.user).filter(is_temporary=False)
            message = get_object_or_404(Message, pk=pk, conversation__in=chats)
        artifact = service.create(
            request.user,
            kind=data["kind"],
            title=data["title"],
            content=data.get("content"),
            project=data.get("project"),
            source_message=message,
            by_ai=message is not None and message.role == Message.Role.ASSISTANT,
            request=request,
        )
        return Response(_shown(request, artifact), status=status.HTTP_201_CREATED)


class ArtifactDetailView(APIView):
    required_permissions = {"GET": _READ, "PATCH": _USE, "DELETE": _USE}

    @extend_schema(responses=ArtifactSerializer)
    def get(self, request, pk):
        return Response(_shown(request, _artifact(request, pk)))

    @extend_schema(request=ChangeArtifactSerializer, responses=ArtifactSerializer)
    def patch(self, request, pk):
        artifact = _artifact(request, pk)
        form = ChangeArtifactSerializer(data=request.data, context={"request": request})
        return Response(_shown(request, service.rename(request, artifact, **_valid(form))))

    @extend_schema(responses={204: None})
    def delete(self, request, pk):
        service.delete(request, _artifact(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ArtifactContentView(APIView):
    """The editors save here every few seconds."""

    required_permissions = {"PUT": _USE}
    parser_classes = [ContentParser]

    @extend_schema(request=SaveSerializer, responses=SavedSerializer)
    def put(self, request, pk):
        artifact = _artifact(request, pk)
        saved = service.save(request, artifact, **_valid(SaveSerializer(data=request.data)))
        return Response(SavedSerializer(saved).data)


class ArtifactCopyView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=None, responses={201: ArtifactBriefSerializer})
    def post(self, request, pk):
        made = service.duplicate(request, _artifact(request, pk))
        return Response(ArtifactBriefSerializer(made).data, status=status.HTTP_201_CREATED)


# --- versions


class ArtifactVersionListView(generics.ListAPIView):
    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = ArtifactVersionSerializer
    pagination_class = None  # service.MAX_VERSIONS keeps the list short.

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ArtifactVersion.objects.none()
        artifact = _artifact(self.request, self.kwargs["pk"])
        return artifact.versions.defer("content").select_related("author")

    @extend_schema(
        request=NameVersionSerializer,
        responses={201: ArtifactVersionSerializer},
        description="Keep the present state under a name.",
    )
    def post(self, request, pk):
        artifact = _artifact(request, pk)
        data = _valid(NameVersionSerializer(data=request.data))
        version = service.name_version(request, artifact, data["name"])
        return Response(ArtifactVersionSerializer(version).data, status=status.HTTP_201_CREATED)


def _version(artifact, number) -> ArtifactVersion:
    return get_object_or_404(artifact.versions.select_related("author"), number=number)


class ArtifactVersionDetailView(APIView):
    required_permissions = {"GET": _READ}

    @extend_schema(responses=ArtifactVersionContentSerializer)
    def get(self, request, pk, number):
        artifact = _artifact(request, pk)
        version = _version(artifact, number)
        version.content = _content(request, artifact, version.content)
        return Response(ArtifactVersionContentSerializer(version).data)


class ArtifactRestoreView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=RestoreSerializer, responses=ArtifactSerializer)
    def post(self, request, pk, number):
        artifact = _artifact(request, pk)
        data = _valid(RestoreSerializer(data=request.data))
        restored = service.restore(request, artifact, _version(artifact, number), **data)
        return Response(_shown(request, restored))


# --- comments


class CommentListView(generics.ListAPIView):
    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = CommentSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ArtifactComment.objects.none()
        artifact = _artifact(self.request, self.kwargs["pk"])
        replies = Prefetch("replies", ArtifactComment.objects.order_by("created_at", "id"))
        return artifact.comments.filter(parent=None).prefetch_related(replies)

    @extend_schema(request=NewCommentSerializer, responses={201: ReplySerializer})
    def post(self, request, pk):
        artifact = _artifact(request, pk)
        data = _valid(NewCommentSerializer(data=request.data))
        if parent := data.get("parent"):
            data["parent"] = get_object_or_404(artifact.comments, pk=parent)
        made = service.add_comment(request, artifact, **data)
        body = ReplySerializer(made, context={"request": request}).data
        return Response(body, status=status.HTTP_201_CREATED)


class CommentDetailView(APIView):
    required_permissions = {"PATCH": _USE, "DELETE": _USE}

    def _comment(self, request, pk, comment) -> ArtifactComment:
        found = _artifact(request, pk).comments.select_related("artifact")
        return get_object_or_404(found, pk=comment)

    @extend_schema(request=ChangeCommentSerializer, responses=ReplySerializer)
    def patch(self, request, pk, comment):
        data = _valid(ChangeCommentSerializer(data=request.data))
        changed = service.change_comment(request, self._comment(request, pk, comment), **data)
        return Response(ReplySerializer(changed, context={"request": request}).data)

    @extend_schema(responses={204: None})
    def delete(self, request, pk, comment):
        service.delete_comment(request, self._comment(request, pk, comment))
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- files


class ArtifactFileListView(APIView):
    required_permissions = {"POST": _USE}
    parser_classes = [MultiPartParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"

    @extend_schema(request=ImageUploadSerializer, responses={201: ArtifactFileSerializer})
    def post(self, request, pk):
        artifact = _artifact(request, pk)
        upload = _valid(ImageUploadSerializer(data=request.data))["file"]
        file = service.upload_image(request, artifact, upload)
        return Response(ArtifactFileSerializer(file).data, status=status.HTTP_201_CREATED)


class ArtifactFileView(APIView):
    """A picture to show, or the original file as a download."""

    required_permissions = {"GET": _READ}

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk, file):
        found = get_object_or_404(_artifact(request, pk).files, pk=file)
        path = store.path_of(found)
        if not path.is_file():
            raise Http404
        is_image = found.role == ArtifactFile.Role.IMAGE
        response = FileResponse(
            path.open("rb"),
            as_attachment=not is_image,
            filename=found.name,
            content_type=found.media_type,
        )
        if is_image:
            # A picture never changes. `private` keeps it out of shared caches.
            response["Cache-Control"] = "private, max-age=3600"
        else:
            detail = {"file": found.name}
            record("artifacts.download", request=request, target=found.artifact, detail=detail)
        return response


# --- work with a model, and files to and from Office


class SlideOptionsView(APIView):
    required_permissions = {"GET": _READ}

    @extend_schema(responses=SlideOptionsSerializer)
    def get(self, request):
        return Response({"themes": slides.THEMES, "layouts": slides.LAYOUTS})


def _queued(job) -> Response:
    return Response(StudioJobSerializer(job).data, status=status.HTTP_202_ACCEPTED)


def _plain(data: dict, *names) -> dict:
    """What a job keeps: ids as text."""
    return {name: str(data[name]) if data.get(name) else None for name in names}


class GenerateArtifactView(APIView):
    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "generate"

    @extend_schema(request=GenerateArtifactSerializer, responses={202: StudioJobSerializer})
    def post(self, request):
        data = _valid(GenerateArtifactSerializer(data=request.data, context={"request": request}))
        project, options = data.get("project"), dict(data.get("options") or {})
        if project is not None:
            require(request.user, project, Level.EDIT)
        if sheet := options.get("sheet"):
            sheets = Artifact.objects.visible_to(request.user).filter(kind=Artifact.Kind.SHEET)
            options["sheet"] = str(get_object_or_404(sheets, pk=sheet).pk)
        choose_model(data.get("model"), project)  # Says at once when there is none.
        asked = {
            "kind": data["kind"],
            "prompt": data["prompt"],
            "sources": check_sources(request.user, data.get("sources"), project),
            "options": options,
            "project": str(project.pk) if project else None,
        } | _plain(data, "model")
        return _queued(jobs.queue(request.user, StudioJob.Task.CREATE, asked))


class AssistView(APIView):
    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "generate"
    parser_classes = [ContentParser]

    @extend_schema(request=AssistSerializer, responses={202: StudioJobSerializer})
    def post(self, request, pk):
        artifact = _artifact(request, pk)
        service.require_edit(request.user, artifact)
        data = _valid(AssistSerializer(data=request.data, context={"kind": artifact.kind}))
        choose_model(data.get("model"), artifact.project)
        asked = {
            "action": data["action"],
            "text": data["text"],
            "instruction": data["instruction"],
            "options": data["options"],
            "sources": check_sources(request.user, data["sources"], artifact.project),
        } | _plain(data, "model")
        return _queued(jobs.queue(request.user, StudioJob.Task.ASSIST, asked, artifact))


class ExportView(APIView):
    required_permissions = {"POST": _READ}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "generate"

    @extend_schema(request=ExportSerializer, responses={202: StudioJobSerializer})
    def post(self, request, pk):
        artifact = _artifact(request, pk)
        data = _valid(ExportSerializer(data=request.data, context={"kind": artifact.kind}))
        return _queued(jobs.queue(request.user, StudioJob.Task.EXPORT, dict(data), artifact))


class ImportView(APIView):
    """Open a file from Office for editing. The file itself is kept beside the artifact."""

    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"
    parser_classes = [MultiPartParser]

    @extend_schema(request=ImportSerializer, responses={202: StudioJobSerializer})
    def post(self, request):
        data = _valid(ImportSerializer(data=request.data, context={"request": request}))
        upload, project = data["file"], data.get("project")
        if project is not None:
            require(request.user, project, Level.EDIT)
        extension = Path(upload.name).suffix.lower().lstrip(".")
        kind = converter.kind_for(extension)
        if kind is None:
            raise ValidationError({"file": ["This type of file cannot be opened for editing."]})
        if upload.size > settings.MAX_IMPORT_MB * 1024 * 1024:
            raise ValidationError({"file": [f"At most {settings.MAX_IMPORT_MB} MB can be opened."]})
        asked = {
            "name": upload.name[:300],
            "extension": extension,
            "kind": kind,
            "project": str(project.pk) if project else None,
        }
        pk = uuid7()
        store.write(store.import_path(pk), upload)
        return _queued(jobs.queue(request.user, StudioJob.Task.IMPORT, asked, pk=pk))


def _job(request, pk) -> StudioJob:
    return get_object_or_404(StudioJob, pk=pk, user=request.user)


class StudioJobView(APIView):
    required_permissions = {"GET": _READ}

    @extend_schema(responses=StudioJobSerializer)
    def get(self, request, pk):
        return Response(StudioJobSerializer(_job(request, pk)).data)


class StudioJobCancelView(APIView):
    required_permissions = {"POST": _READ}

    @extend_schema(request=None, responses=StudioJobSerializer)
    def post(self, request, pk):
        return Response(StudioJobSerializer(jobs.cancel(_job(request, pk))).data)


class StudioJobFileView(APIView):
    """The finished file, for a day. Access to the artifact is checked again."""

    required_permissions = {"GET": _READ}

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        job = _job(request, pk)
        path = store.export_path(job.pk)
        if job.status != StudioJob.Status.DONE or not path.is_file():
            raise Http404
        _artifact(request, job.artifact_id)
        name = job.result["file"]
        kind = converter.MEDIA_TYPES[name.rpartition(".")[2]]
        return FileResponse(path.open("rb"), as_attachment=True, filename=name, content_type=kind)
