import structlog
from celery import shared_task

from . import service

log = structlog.get_logger(__name__)


@shared_task
def verify_chain():
    result = service.verify()
    if result.broken_at is not None:
        log.critical("audit_chain_broken", seq=result.broken_at)
    service.record(
        "audit.verify",
        success=result.broken_at is None,
        detail={"checked": result.checked, "broken_at": result.broken_at},
    )
