from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from . import jobs

EXPORT_HOURS = 24


@shared_task
def run(job_id):
    jobs.run(job_id)


@shared_task
def fail_lost():
    jobs.fail_lost()


@shared_task
def purge():
    now = timezone.now()
    jobs.purge(
        now - timedelta(days=settings.DELETED_ARTIFACT_DAYS), now - timedelta(hours=EXPORT_HOURS)
    )
