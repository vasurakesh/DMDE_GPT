from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from . import engine


@shared_task
def work(run_id):
    engine.work(run_id)


@shared_task
def recover():
    engine.recover()


@shared_task
def purge():
    engine.purge(timezone.now() - timedelta(days=settings.FINISHED_RUN_DAYS))
