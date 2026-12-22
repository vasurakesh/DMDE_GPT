from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.service import record
from core.exceptions import Conflict

from .models import ModelProvider, RegisteredModel
from .serializers import (
    AvailableModelSerializer,
    ProviderSerializer,
    RegisteredModelSerializer,
    RegistryStatusSerializer,
)
from .status import read_status

_MANAGE = ["models.manage"]


class AuditedMixin:
    """Record each create, update and delete together with the change itself."""

    audit_name = ""

    def perform_create(self, serializer):
        with transaction.atomic():
            target = serializer.save()
            self._record("create", target, serializer.data)

    def perform_update(self, serializer):
        with transaction.atomic():
            target = serializer.save()
            self._record("update", target, self.request.data)

    def perform_destroy(self, instance):
        try:
            with transaction.atomic():
                self._record("delete", instance, {"name": str(instance)})
                instance.delete()
        except ProtectedError as error:
            raise Conflict("This is still in use, so it can only be turned off.") from error

    def _record(self, verb, target, detail):
        record(f"{self.audit_name}.{verb}", request=self.request, target=target, detail=detail)


class ProviderListView(AuditedMixin, generics.ListCreateAPIView):
    required_permissions = {"GET": _MANAGE, "POST": _MANAGE}
    queryset = ModelProvider.objects.all()
    serializer_class = ProviderSerializer
    pagination_class = None
    audit_name = "providers"


class ProviderDetailView(AuditedMixin, generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _MANAGE, "PATCH": _MANAGE, "DELETE": _MANAGE}
    queryset = ModelProvider.objects.all()
    serializer_class = ProviderSerializer
    http_method_names = ["get", "patch", "delete", "options"]
    audit_name = "providers"


class ModelListView(AuditedMixin, generics.ListCreateAPIView):
    required_permissions = {"GET": _MANAGE, "POST": _MANAGE}
    queryset = RegisteredModel.objects.select_related("provider")
    serializer_class = RegisteredModelSerializer
    pagination_class = None
    audit_name = "models"


class ModelDetailView(AuditedMixin, generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _MANAGE, "PATCH": _MANAGE, "DELETE": _MANAGE}
    queryset = RegisteredModel.objects.select_related("provider")
    serializer_class = RegisteredModelSerializer
    http_method_names = ["get", "patch", "delete", "options"]
    audit_name = "models"

    def perform_update(self, serializer):
        turned_off = serializer.validated_data.get("is_active") is False
        if turned_off and serializer.instance.is_default:
            raise Conflict("Choose another default model before turning this one off.")
        super().perform_update(serializer)


class ModelDefaultView(APIView):
    """Make an active model the default for its role."""

    required_permissions = {"POST": _MANAGE}

    @extend_schema(request=None, responses=RegisteredModelSerializer)
    def post(self, request, pk):
        with transaction.atomic():
            model = get_object_or_404(RegisteredModel.objects.select_for_update(), pk=pk)
            if not model.is_active:
                raise Conflict("Turn the model on before making it the default.")
            RegisteredModel.objects.filter(role=model.role, is_default=True).update(
                is_default=False
            )
            model.is_default = True
            model.save(update_fields=["is_default", "updated_at"])
            record("models.set_default", request=request, target=model)
        return Response(RegisteredModelSerializer(model).data)


class RegistryStatusView(APIView):
    required_permissions = {"GET": _MANAGE}

    @extend_schema(responses=RegistryStatusSerializer)
    def get(self, request):
        status = read_status()
        known = {
            (str(provider), name)
            for provider, name in RegisteredModel.objects.values_list("provider_id", "engine_name")
        }
        unregistered = [
            {"provider": p["id"], "provider_name": p["name"], "engine_name": name}
            for p in status["providers"]
            for name in p["installed"]
            # Ollama lists "name:latest" for a model that was created as "name".
            if not {(p["id"], name), (p["id"], name.removesuffix(":latest"))} & known
        ]
        return Response(
            RegistryStatusSerializer(
                {
                    "gateway_ok": status["gateway_ok"],
                    "providers": status["providers"],
                    "models": status["models"],
                    "unregistered": unregistered,
                }
            ).data
        )


class AvailableModelsView(APIView):
    required_permissions = {"GET": ["chat.use"]}

    @extend_schema(responses=AvailableModelSerializer(many=True))
    def get(self, request):
        models = RegisteredModel.objects.filter(
            is_active=True, provider__is_enabled=True, role=RegisteredModel.Role.CHAT
        )
        available = {m["id"] for m in read_status()["models"] if m["available"]}
        return Response(
            AvailableModelSerializer(models, many=True, context={"available": available}).data
        )
