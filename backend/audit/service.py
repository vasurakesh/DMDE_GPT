"""The only place that writes to the audit log."""

import hashlib
import json
from dataclasses import dataclass

from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, transaction
from django.utils import timezone

from core.middleware import client_ip

from .models import AuditLog

GENESIS = "0" * 64
_LOCK_ID = 7_214_001


def record(action, *, request=None, actor=None, target=None, success=True, detail=None):
    """Append an entry. Call it inside the same transaction as the change it describes."""
    if actor is None and request is not None and request.user.is_authenticated:
        actor = request.user
    entry = AuditLog(
        created_at=timezone.now(),
        actor_id=getattr(actor, "pk", None),
        actor_name=getattr(actor, "username", "") or "",
        ip_address=client_ip(request) if request is not None else None,
        action=action,
        object_type=target._meta.model_name if target is not None else "",
        object_id=str(target.pk) if target is not None else "",
        success=success,
        # Plain JSON values only, so that the hash is the same after a trip through the database.
        detail=json.loads(json.dumps(detail or {}, cls=DjangoJSONEncoder)),
    )
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_LOCK_ID])
        last = AuditLog.objects.order_by("-seq").values_list("hash", flat=True).first()
        entry.prev_hash = last or GENESIS
        entry.hash = compute_hash(entry)
        entry.save(force_insert=True)
    return entry


def compute_hash(entry: AuditLog) -> str:
    payload = [
        entry.prev_hash,
        entry.created_at.isoformat(),
        str(entry.actor_id or ""),
        entry.actor_name,
        str(entry.ip_address or ""),
        entry.action,
        entry.object_type,
        entry.object_id,
        entry.success,
        entry.detail,
    ]
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


@dataclass
class ChainResult:
    checked: int
    broken_at: int | None
    last_hash: str


def verify() -> ChainResult:
    """Recompute the chain from the first row. broken_at is the first row that does not match."""
    previous, checked = GENESIS, 0
    for entry in AuditLog.objects.order_by("seq").iterator(chunk_size=2000):
        if entry.prev_hash != previous or compute_hash(entry) != entry.hash:
            return ChainResult(checked, entry.seq, previous)
        previous = entry.hash
        checked += 1
    return ChainResult(checked, None, previous)
