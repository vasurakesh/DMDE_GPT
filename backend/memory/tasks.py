from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from .models import Note


@shared_task
def purge_deleted_notes():
    """Erase deleted notes once the recovery period has passed."""
    before = timezone.now() - timedelta(days=settings.DELETED_CHAT_DAYS)
    Note.objects.filter(deleted_at__lt=before).delete()
