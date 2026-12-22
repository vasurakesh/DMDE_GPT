import structlog
from django.db import OperationalError
from redis.exceptions import ConnectionError as ValkeyConnectionError
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler

log = structlog.get_logger(__name__)


class ServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "A required service is not available. Try again shortly."
    default_code = "service_unavailable"


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state."
    default_code = "conflict"


def handler(exc, context):
    """Return every error as {"detail", "code", "fields"?}, and never leak internals."""
    if isinstance(exc, (OperationalError, ValkeyConnectionError)):
        log.error("dependency_unavailable", exc_info=exc)
        exc = ServiceUnavailable()
    response = exception_handler(exc, context)
    if response is None:
        log.error("unhandled_exception", exc_info=exc)
        return Response(
            {"detail": "Something went wrong on the server.", "code": "server_error"}, status=500
        )
    data = response.data
    if isinstance(data, dict) and "detail" in data:
        code = getattr(data["detail"], "code", "error")
        response.data = {"detail": str(data["detail"]), "code": code}
    else:
        fields = data if isinstance(data, dict) else {"non_field_errors": data}
        response.data = {
            "detail": _first_message(fields),
            "code": "invalid",
            "fields": fields,
        }
    return response


def _first_message(value) -> str:
    while isinstance(value, (dict, list)) and value:
        value = next(iter(value.values())) if isinstance(value, dict) else value[0]
    return str(value) if value else "The request is not valid."
