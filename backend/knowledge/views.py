import mimetypes

from django.db.models import Count, ExpressionWrapper, F, FloatField, Q
from django.db.models.functions import Extract
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from access.grants import grants_on
from access.models import AccessGrant
from access.serializers import AccessSerializer
from accounts.models import User, UserGroup
from audit.service import record
from core.ids import as_uuid
from models_registry.models import RegisteredModel
from projects.models import Project

from . import changes, files, inference, ingest, search_queue, service
from .models import (
    DOCUMENT,
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    KnowledgeLibrary,
    RetrievalSettings,
)
from .serializers import (
    ChangeSerializer,
    ChunkSerializer,
    DocumentAccessSerializer,
    DocumentDetailSerializer,
    DocumentSerializer,
    KnowledgeStatusSerializer,
    LibraryOwnerSerializer,
    LibrarySerializer,
    PrincipalSerializer,
    RetrievalSettingsSerializer,
    SearchHitSerializer,
    SearchSerializer,
    SectionSerializer,
    UploadSerializer,
    VersionSerializer,
)
from .vectors import VectorStoreError, index_name, store

_READ = ["knowledge.read"]
_USE = ["knowledge.use"]
_ADMIN = ["knowledge.admin"]
_PROJECTS = ["projects.use", "knowledge.use"]
Level = AccessGrant.Level
_DOCUMENTS = Count("documents", filter=Q(documents__deleted_at=None))


def _library(request, pk) -> KnowledgeLibrary:
    return get_object_or_404(KnowledgeLibrary.objects.visible_to(request.user), pk=pk)


def _counted(user):
    """Documents that are closed to this person are not counted either."""
    count = Count("documents", filter=Q(documents__in=Document.objects.visible_to(user)))
    libraries = KnowledgeLibrary.objects.visible_to(user).select_related("owner", "project")
    return libraries.annotate(document_count=count)


def _document(request, pk) -> Document:
    documents = Document.objects.visible_to(request.user).select_related(
        "library__owner", "library__project"
    )
    return get_object_or_404(documents, pk=pk)


def _version(request, pk) -> DocumentVersion:
    visible = Document.objects.visible_to(request.user)
    versions = DocumentVersion.objects.select_related("document__library", "job")
    return get_object_or_404(versions, pk=pk, document__in=visible)


def _asked_project(request) -> Project | None:
    if pk := request.query_params.get("project"):
        return get_object_or_404(Project.objects.visible_to(request.user), pk=as_uuid(pk))
    return None


def _upload(request):
    form = UploadSerializer(data=request.data)
    form.is_valid(raise_exception=True)
    return form.validated_data["file"]


class LibraryListView(generics.ListCreateAPIView):
    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = LibrarySerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return KnowledgeLibrary.objects.none()
        libraries = _counted(self.request.user)
        if project := _asked_project(self.request):
            libraries = libraries.of_project(project)
        return libraries.order_by("-is_personal", "name")

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "project",
                OpenApiTypes.UUID,
                description="Its notebooks, and the connected libraries that you can open.",
            )
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def perform_create(self, serializer):
        service.create_library(self.request, serializer)


class LibraryDetailView(generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _READ, "PATCH": _USE, "DELETE": _USE}
    serializer_class = LibrarySerializer
    http_method_names = ["get", "patch", "delete", "options"]

    def get_queryset(self):
        return _counted(self.request.user)

    def perform_update(self, serializer):
        service.require(self.request.user, serializer.instance, Level.MANAGE)
        serializer.save()

    def perform_destroy(self, instance):
        service.delete_library(self.request, instance)


class LibraryAccessView(APIView):
    required_permissions = {"GET": _USE, "PUT": _USE}

    def _answer(self, library):
        holder = library.project.owner if library.project else library.owner
        rows = {"owner_name": holder.display_name, "grants": library.grants()}
        return Response(AccessSerializer(rows).data)

    @extend_schema(responses=AccessSerializer)
    def get(self, request, pk):
        library = _library(request, pk)
        service.require(request.user, library, Level.MANAGE)
        return self._answer(library)

    @extend_schema(request=AccessSerializer, responses=AccessSerializer)
    def put(self, request, pk):
        library = _library(request, pk)
        service.require(request.user, library, Level.MANAGE)
        form = AccessSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        service.set_library_access(request, library, form.validated_data["grants"])
        return self._answer(library)


class _DocumentList(generics.ListAPIView):
    serializer_class = DocumentSerializer

    def documents(self):
        return Document.objects.visible_to(self.request.user)

    def get_queryset(self):
        documents = self.documents().select_related("library__project")
        params = self.request.query_params
        if search := params.get("search", "").strip():
            documents = documents.filter(Q(title__icontains=search) | Q(tags__contains=[search]))
        if tag := params.get("tag", "").strip():
            documents = documents.filter(tags__contains=[tag.lower()])
        if params.get("ready") == "true":
            documents = documents.filter(current_version__isnull=False)
        return documents.order_by("-updated_at")

    def paginate_queryset(self, queryset):
        page = super().paginate_queryset(queryset)
        versions = (
            DocumentVersion.objects.filter(document__in=[d.pk for d in page])
            .select_related("job", "created_by")
            .order_by("document_id", "-number")
            .distinct("document_id")
        )
        self.latest = {version.document_id: version for version in versions}
        return page

    def get_serializer_context(self):
        return super().get_serializer_context() | {"latest": getattr(self, "latest", {})}


_FILTERS = [
    OpenApiParameter("search", str),
    OpenApiParameter("tag", str),
    OpenApiParameter("ready", bool, description="Only documents that can be searched already."),
]


class LibraryDocumentsView(_DocumentList):
    required_permissions = {"GET": _READ, "POST": _USE}
    throttle_scope = "upload"
    parser_classes = [MultiPartParser]

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "POST" else []

    def documents(self):
        return super().documents().filter(library=_library(self.request, self.kwargs["pk"]))

    @extend_schema(parameters=_FILTERS)
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(request=UploadSerializer, responses={201: DocumentSerializer})
    def post(self, request, pk):
        document = service.add_document(request, _library(request, pk), _upload(request))
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class DocumentListView(_DocumentList):
    """Documents of all libraries together, for choosing sources."""

    required_permissions = {"GET": _READ}

    def documents(self):
        project = _asked_project(self.request)
        if project is None:
            return super().documents()
        libraries = KnowledgeLibrary.objects.visible_to(self.request.user).of_project(project)
        return super().documents().filter(library__in=libraries.values("pk"))

    @extend_schema(parameters=[*_FILTERS, OpenApiParameter("project", OpenApiTypes.UUID)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class MyFilesView(APIView):
    """Adds a file to the person's own library, which is made at the first upload."""

    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"
    parser_classes = [MultiPartParser]

    @extend_schema(request=UploadSerializer, responses={201: DocumentSerializer})
    def post(self, request):
        upload = _upload(request)
        document = service.add_document(request, service.personal_library(request.user), upload)
        return Response(DocumentSerializer(document).data, status=status.HTTP_201_CREATED)


class DocumentDetailView(generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _READ, "PATCH": _USE, "DELETE": _USE}
    serializer_class = DocumentDetailSerializer
    http_method_names = ["get", "patch", "delete", "options"]

    def get_queryset(self):
        return Document.objects.visible_to(self.request.user).select_related("library__project")

    def perform_update(self, serializer):
        service.require(self.request.user, serializer.instance, Level.EDIT)
        serializer.save()

    def perform_destroy(self, instance):
        service.delete_document(self.request, instance)


class DocumentAccessView(APIView):
    required_permissions = {"GET": _USE, "PUT": _USE}

    def _answer(self, document):
        rows = {
            "is_restricted": document.is_restricted,
            "grants": grants_on(DOCUMENT, document.pk),
        }
        return Response(DocumentAccessSerializer(rows).data)

    @extend_schema(responses=DocumentAccessSerializer)
    def get(self, request, pk):
        document = _document(request, pk)
        service.require(request.user, document.library, Level.MANAGE)
        return self._answer(document)

    @extend_schema(request=DocumentAccessSerializer, responses=DocumentAccessSerializer)
    def put(self, request, pk):
        document = _document(request, pk)
        service.require(request.user, document.library, Level.MANAGE)
        form = DocumentAccessSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        service.set_document_access(request, document, **form.validated_data)
        return self._answer(document)


class DocumentVersionsView(APIView):
    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "upload"
    parser_classes = [MultiPartParser]

    @extend_schema(request=UploadSerializer, responses={201: VersionSerializer})
    def post(self, request, pk):
        document = _document(request, pk)
        service.require(request.user, document, Level.EDIT)
        version = service.add_version(request, document, _upload(request))
        return Response(VersionSerializer(version).data, status=status.HTTP_201_CREATED)


class VersionRetryView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=None, responses={202: None})
    def post(self, request, pk):
        service.retry(request, _version(request, pk))
        return Response(status=status.HTTP_202_ACCEPTED)


class VersionFileView(APIView):
    """The original file, always as a download. A browser must never run what someone uploaded."""

    required_permissions = {"GET": _READ}

    @extend_schema(responses={(200, "application/octet-stream"): OpenApiTypes.BINARY})
    def get(self, request, pk):
        version = _version(request, pk)
        path = files.original_path(version)
        if not path.is_file():
            raise Http404
        record(
            "documents.download",
            request=request,
            target=version.document,
            detail={"version": version.number},
        )
        kind = mimetypes.guess_type(version.file_name)[0] or "application/octet-stream"
        return FileResponse(
            path.open("rb"), as_attachment=True, filename=version.file_name, content_type=kind
        )


class VersionPageView(APIView):
    """A picture of one page."""

    required_permissions = {"GET": _READ}

    @extend_schema(responses={(200, "image/webp"): OpenApiTypes.BINARY})
    def get(self, request, pk, number):
        path = files.page_image(_version(request, pk), number)
        if not path.is_file():
            raise Http404
        response = FileResponse(path.open("rb"), content_type="image/webp")
        # A page never changes. `private` keeps it out of shared caches.
        response["Cache-Control"] = "private, max-age=3600"
        return response


class VersionSectionsView(generics.ListAPIView):
    """The text of a version as it was read, for documents without pages."""

    required_permissions = {"GET": _READ}
    serializer_class = SectionSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return DocumentChunk.objects.none()
        version = _version(self.request, self.kwargs["pk"])
        sections = version.chunks.filter(parent=None).order_by("position")
        if around := self.request.query_params.get("around", ""):
            if around.isdigit():
                sections = sections.filter(position__gte=int(around))
        return sections

    @extend_schema(
        parameters=[OpenApiParameter("around", int, description="Start at this position.")]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class VersionChangesView(APIView):
    """What changed since an earlier version."""

    required_permissions = {"GET": _READ}

    @extend_schema(
        parameters=[OpenApiParameter("since", OpenApiTypes.UUID, required=True)],
        responses=ChangeSerializer(many=True),
    )
    def get(self, request, pk):
        new = _version(request, pk)
        since = (
            generics.get_object_or_404(new.document.versions, pk=request.query_params["since"])
            if "since" in request.query_params
            else None
        )
        ready = DocumentVersion.Status.READY
        if since is None or since.status != ready or new.status != ready:
            raise Http404
        return Response(ChangeSerializer(changes.compare_versions(since, new), many=True).data)


class ChunkView(APIView):
    """The place in a document that a citation points to."""

    required_permissions = {"GET": _READ}

    @extend_schema(responses=ChunkSerializer)
    def get(self, request, pk):
        visible = Document.objects.visible_to(request.user)
        chunks = _chunks().filter(version__document__in=visible, parent__isnull=False)
        chunk = get_object_or_404(chunks, pk=pk)
        record("documents.open", request=request, target=chunk.version.document)
        return Response(ChunkSerializer(chunk).data)


def _chunks():
    return DocumentChunk.objects.select_related("version__document__library", "parent")


class SearchView(APIView):
    required_permissions = {"POST": _READ}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "search"

    @extend_schema(request=SearchSerializer, responses=SearchHitSerializer(many=True))
    def post(self, request):
        form = SearchSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        hits = search_queue.ask(request.user, **form.validated_data)
        # Read again with the person's own rights, not trusting what came back.
        visible = Document.objects.visible_to(request.user)
        found = {
            str(chunk.pk): chunk
            for chunk in _chunks().filter(
                pk__in=[hit["chunk"] for hit in hits], version__document__in=visible
            )
        }
        rows = [
            {"score": hit["score"], "chunk": found[hit["chunk"]]}
            for hit in hits
            if hit["chunk"] in found
        ]
        return Response(SearchHitSerializer(rows, many=True).data)


class ProjectLibraryView(APIView):
    """A library that answers in a project may use, for those members who can open it."""

    required_permissions = {"PUT": _PROJECTS, "DELETE": _PROJECTS}

    def _project(self, request, pk) -> Project:
        return get_object_or_404(Project.objects.visible_to(request.user), pk=pk)

    @extend_schema(request=None, responses={204: None})
    def put(self, request, pk, library):
        service.link_library(request, self._project(request, pk), _library(request, library))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses={204: None})
    def delete(self, request, pk, library):
        service.unlink_library(request, self._project(request, pk), library)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PrincipalsView(APIView):
    """People and groups to share with, by name."""

    required_permissions = {"GET": _USE}

    @extend_schema(
        parameters=[OpenApiParameter("search", str)], responses=PrincipalSerializer(many=True)
    )
    def get(self, request):
        search = request.query_params.get("search", "").strip()
        groups = UserGroup.objects.filter(name__icontains=search)[:10]
        people = User.objects.filter(
            Q(display_name__icontains=search) | Q(username__icontains=search), is_active=True
        ).order_by("display_name")[:10]
        rows = [
            {"principal": "group", "id": g.pk, "name": g.name, "detail": g.description}
            for g in groups
        ] + [
            {"principal": "user", "id": u.pk, "name": u.display_name, "detail": u.username}
            for u in people
        ]
        return Response(PrincipalSerializer(rows, many=True).data)


# --- administration


class KnowledgeStatusView(APIView):
    required_permissions = {"GET": _ADMIN}

    @extend_schema(responses=KnowledgeStatusSerializer)
    def get(self, request):
        return Response(KnowledgeStatusSerializer(_status()).data)


def _status() -> dict:
    jobs = IngestionJob.objects.filter(version__document__in=Document.objects.live())
    options = RetrievalSettings.load()
    embedding = inference.default_model(RegisteredModel.Role.EMBEDDING)
    reranking = inference.default_model(RegisteredModel.Role.RERANKING)
    try:
        vectors = sum(store().count(index_name(model)) for model in ingest.used_models())
    except VectorStoreError:
        vectors = None
    failures = jobs.filter(status=IngestionJob.Status.FAILED).select_related(
        "version__document__library__owner"
    )
    taken = ExpressionWrapper(
        Extract(F("finished_at") - F("started_at"), "epoch"), output_field=FloatField()
    )
    seconds = sorted(
        jobs.filter(status=IngestionJob.Status.DONE)
        .annotate(taken=taken)
        .order_by("-finished_at")
        .values_list("taken", flat=True)[:200]
    )
    return {
        "documents": Document.objects.live().count(),
        "libraries": KnowledgeLibrary.objects.filter(
            deleted_at=None, project__deleted_at=None
        ).count(),
        "file_bytes": files.used_bytes(),
        "vectors": vectors,
        "waiting": jobs.filter(status=IngestionJob.Status.QUEUED).count(),
        "running": jobs.filter(status=IngestionJob.Status.RUNNING).count(),
        "failed": failures.count(),
        "median_seconds": round(seconds[len(seconds) // 2]) if seconds else None,
        "embedding_model": embedding.display_name if embedding else None,
        "search_model": options.search_model.display_name if options.search_model else None,
        "reranking_model": reranking.display_name if reranking else None,
        "to_reindex": ingest.missing_versions(embedding).count() if embedding else 0,
        "settings": options,
        "failures": failures.order_by("-finished_at")[:50],
    }


class RetrievalSettingsView(APIView):
    required_permissions = {"PATCH": _ADMIN}

    @extend_schema(request=RetrievalSettingsSerializer, responses=RetrievalSettingsSerializer)
    def patch(self, request):
        form = RetrievalSettingsSerializer(
            RetrievalSettings.load(), data=request.data, partial=True
        )
        form.is_valid(raise_exception=True)
        form.save()
        record("knowledge.settings", request=request, detail=form.validated_data)
        return Response(form.data)


class LibraryOwnersView(generics.ListAPIView):
    required_permissions = {"GET": _ADMIN}
    serializer_class = LibraryOwnerSerializer
    queryset = (
        KnowledgeLibrary.objects.filter(deleted_at=None, is_personal=False, project=None)
        .select_related("owner")
        .annotate(document_count=_DOCUMENTS)
        .order_by("name")
    )


class LibraryOwnerView(APIView):
    """Give a library to someone else, or approve it as material from outside."""

    required_permissions = {"PATCH": _ADMIN}

    @extend_schema(request=LibraryOwnerSerializer, responses=LibraryOwnerSerializer)
    def patch(self, request, pk):
        library = get_object_or_404(KnowledgeLibrary, pk=pk, deleted_at=None)
        form = LibraryOwnerSerializer(library, data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        if owner := form.validated_data.get("owner"):
            service.set_owner(request, library, owner)
        if "is_imported" in form.validated_data:
            service.set_imported(request, library, form.validated_data["is_imported"])
        return Response(LibraryOwnerSerializer(library).data)
