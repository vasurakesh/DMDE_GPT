from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from .models import Conversation


@shared_task
def purge_expired_conversations():
    """Erase temporary chats past their time, and deleted chats past the recovery period."""
    now = timezone.now()
    deleted_before = now - timedelta(days=settings.DELETED_CHAT_DAYS)
    Conversation.objects.filter(Q(expires_at__lt=now) | Q(deleted_at__lt=deleted_before)).delete()
