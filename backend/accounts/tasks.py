from celery import shared_task
from django.contrib.sessions.models import Session
from django.utils import timezone

from .models import UserSession


@shared_task
def purge_expired_sessions():
    Session.objects.filter(expire_date__lt=timezone.now()).delete()
    live = Session.objects.values("session_key")
    UserSession.objects.exclude(session_key__in=live).delete()
