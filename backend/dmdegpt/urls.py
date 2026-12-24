from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from access.permissions import HasRequiredPermissions
from core.views import LiveView, ReadyView


class SchemaView(SpectacularAPIView):
    permission_classes = [HasRequiredPermissions]  # The package's own default is open to all.
    required_permissions = {"GET": []}


urlpatterns = [
    path("api/health/live", LiveView.as_view()),
    path("api/health/ready", ReadyView.as_view()),
    path("api/schema", SchemaView.as_view()),
    path("api/", include("accounts.urls")),
    path("api/", include("models_registry.urls")),
    path("api/", include("projects.urls")),
    path("api/", include("chat.urls")),
    path("api/", include("knowledge.urls")),
    path("api/", include("memory.urls")),
    path("api/", include("artifacts.urls")),
    path("api/", include("learning.urls")),
    path("api/", include("skills.urls")),
    path("api/", include("agents.urls")),
    path("api/", include("audit.urls")),
    path("api/", include("core.urls")),
]
