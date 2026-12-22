from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from .overview import build_overview, check_dependencies
from .serializers import OverviewSerializer


@extend_schema(exclude=True)
class LiveView(APIView):
    public = True
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok"})


@extend_schema(exclude=True)
class ReadyView(APIView):
    public = True
    authentication_classes = []

    def get(self, request):
        checks = check_dependencies()
        ready = all(checks.values())
        return Response({"status": "ok" if ready else "unavailable"}, status=200 if ready else 503)


class OverviewView(APIView):
    required_permissions = {"GET": ["system.view"]}

    @extend_schema(responses=OverviewSerializer)
    def get(self, request):
        return Response(OverviewSerializer(build_overview()).data)
