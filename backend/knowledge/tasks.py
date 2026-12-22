from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from access.grants import remove_grants
from core import valkey

from . import files, ingest
from .models import DOCUMENT, LIBRARY, Document, DocumentVersion, KnowledgeLibrary
from .vectors import VectorStoreError

REINDEX_SECONDS = 600
ALIVE_SECONDS = REINDEX_SECONDS + 300
_retry = {
    "autoretry_for": (VectorStoreError,),
    "retry_backoff": 5,
    "retry_backoff_max": 600,
    "max_retries": 20,
}


@shared_task
def process(job_id):
    wait = ingest.run(job_id)
    if wait is not None:
        process.apply_async([job_id], countdown=wait)


@shared_task(**_retry)
def sync_document(document_id):
    ingest.sync_document(document_id)


@shared_task(**_retry)
def sync_library(library_id):
    for pk in Document.objects.filter(library=library_id).values_list("pk", flat=True):
        ingest.sync_document(pk)


@shared_task
def requeue_lost():
    valkey.client().set("knowledge:alive", "1", ex=ALIVE_SECONDS)
    for pk in ingest.requeue_lost():
        process.delay(str(pk))


@shared_task
def reindex():
    ingest.reindex(REINDEX_SECONDS)


@shared_task
def purge_deleted():
    """Erase documents and libraries for good once the recovery period has passed."""
    before = timezone.now() - timedelta(days=settings.DELETED_DOCUMENT_DAYS)
    libraries = list(KnowledgeLibrary.objects.filter(deleted_at__lt=before))
    documents = list(Document.objects.filter(Q(deleted_at__lt=before) | Q(library__in=libraries)))
    for document in documents:
        for version in DocumentVersion.objects.filter(document=document):
            files.remove_version(version)
        document.delete()
    remove_grants(DOCUMENT, [d.pk for d in documents])
    remove_grants(LIBRARY, [library.pk for library in libraries])
    for library in libraries:
        library.delete()
