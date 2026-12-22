import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "dmdegpt.settings")
django_app = get_asgi_application()

from channels.auth import AuthMiddlewareStack  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402
from django.conf import settings  # noqa: E402
from django.urls import path  # noqa: E402

from chat.consumers import MessageStreamConsumer  # noqa: E402
from core.upload_limit import UploadLimit  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": UploadLimit(django_app, settings.MAX_UPLOAD_MB),
        "websocket": AllowedHostsOriginValidator(
            AuthMiddlewareStack(
                URLRouter([path("ws/messages/<uuid:message_id>", MessageStreamConsumer.as_asgi())])
            )
        ),
    }
)
