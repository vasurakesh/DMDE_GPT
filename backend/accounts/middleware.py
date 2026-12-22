from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import UserSession

_INTERVAL = timedelta(minutes=1)


class SessionActivityMiddleware:
    """Extend the idle timeout and note when each session was last used, once a minute at most."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = request.session.session_key
        if key and request.user.is_authenticated:
            now = timezone.now()
            stale = UserSession.objects.filter(session_key=key, last_seen_at__lt=now - _INTERVAL)
            if stale.update(last_seen_at=now):
                request.session.set_expiry(settings.SESSION_COOKIE_AGE)
        return self.get_response(request)
