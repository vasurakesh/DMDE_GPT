from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.generics import ListAPIView

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "seq",
            "created_at",
            "actor_id",
            "actor_name",
            "ip_address",
            "action",
            "object_type",
            "object_id",
            "success",
            "detail",
        ]


@extend_schema(
    parameters=[
        OpenApiParameter("action", str, description="Action prefix, such as auth or users."),
        OpenApiParameter("actor", str, description="Username contains."),
    ]
)
class AuditLogView(ListAPIView):
    required_permissions = {"GET": ["audit.view"]}
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.all()

    def filter_queryset(self, queryset):
        if action := self.request.query_params.get("action"):
            queryset = queryset.filter(action__startswith=action)
        if actor := self.request.query_params.get("actor"):
            queryset = queryset.filter(actor_name__icontains=actor)
        return queryset
