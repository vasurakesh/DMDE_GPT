"""Figures for the administration dashboard."""

from datetime import timedelta

import psutil
import structlog
from celery import current_app
from django.conf import settings
from django.db import connection
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from . import valkey

log = structlog.get_logger(__name__)
ACTIVE_WINDOW = timedelta(minutes=15)


def check_dependencies() -> dict[str, bool]:
    """What the web process cannot work without. A chat still works without Qdrant."""
    return {"PostgreSQL": _works(_ping_database), "Valkey": _works(valkey.client().ping)}


def build_overview() -> dict:
    from accounts.models import User, UserSession
    from agents.models import Approval, Run
    from models_registry.models import ModelUsage
    from models_registry.status import read_status

    now = timezone.now()
    day_ago = now - timedelta(days=1)
    status = read_status()
    totals = ModelUsage.objects.filter(created_at__gte=day_ago).aggregate(
        requests=Count("id"),
        tokens=Coalesce(Sum("tokens_in"), 0) + Coalesce(Sum("tokens_out"), 0),
        failed=Count("id", filter=Q(outcome=ModelUsage.Outcome.FAILED)),
    )
    runs = Run.objects.filter(status__in=["queued", "running", "waiting"], parent=None).aggregate(
        agents=Count("id", filter=~Q(kind="workflow")),
        workflows=Count("id", filter=Q(kind="workflow")),
    )
    return {
        "version": settings.VERSION,
        "users_total": User.objects.filter(is_active=True).count(),
        "users_active_now": UserSession.objects.filter(last_seen_at__gte=now - ACTIVE_WINDOW)
        .values("user")
        .distinct()
        .count(),
        "requests_24h": totals["requests"],
        "tokens_24h": totals["tokens"],
        "failed_24h": totals["failed"],
        "running": sum(m["running"] for m in status["models"]),
        "queued": sum(m["queued"] for m in status["models"]),
        "active_agents": runs["agents"],
        "active_workflows": runs["workflows"],
        "waiting_approvals": Approval.objects.filter(decision="pending").count(),
        "services": _services(status),
        "models": _model_rows(day_ago),
        "daily": list(
            ModelUsage.objects.filter(created_at__gte=now - timedelta(days=14))
            .annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                requests=Count("id"),
                tokens=Coalesce(Sum("tokens_in"), 0) + Coalesce(Sum("tokens_out"), 0),
            )
            .order_by("day")
        ),
        "host": _host(),
        "loaded_models": [m for p in status["providers"] for m in p["loaded"]],
    }


def _services(status: dict) -> list[dict]:
    rows = [
        {"name": name, "healthy": ok, "detail": ""} for name, ok in check_dependencies().items()
    ]
    from knowledge.vectors import store

    rows.append({"name": "Qdrant", "healthy": store().healthy(), "detail": ""})
    rows += _worker_rows()
    rows.append(
        {
            "name": "Chat worker",
            "healthy": status["fresh"],
            "detail": "" if status["fresh"] else "No heartbeat in the last 30 seconds",
        }
    )
    rows.append(
        {"name": "Model gateway", "healthy": status["gateway_ok"], "detail": status["error"]}
    )
    rows += [
        {"name": p["name"], "healthy": p["healthy"], "detail": p["error"]}
        for p in status["providers"]
    ]
    from agents import sandbox

    if sandbox.is_set_up():
        try:
            row = {"healthy": True, "detail": sandbox.health()["runtime"]}
        except sandbox.SandboxUnavailable as error:
            row = {"healthy": False, "detail": str(error)}
        rows.append({"name": "Sandbox"} | row)
    return rows


def _worker_rows() -> list[dict]:
    # The main process of a worker answers, even when all of its tasks are long ones.
    workers = {
        "ingest@dmdegpt": "Document processing",
        "studio@dmdegpt": "Studio worker",
        "agent@dmdegpt": "Agent worker",
    }
    try:
        found = current_app.control.inspect(list(workers), timeout=1, limit=len(workers)).ping()
    except Exception:
        found = None
    return [
        {
            "name": name,
            "healthy": worker in (found or {}),
            "detail": "" if worker in (found or {}) else "The worker does not respond",
        }
        for worker, name in workers.items()
    ]


def _model_rows(since) -> list[dict]:
    sql = """
        SELECT m.display_name, count(*), coalesce(sum(u.tokens_in), 0),
               coalesce(sum(u.tokens_out), 0),
               percentile_cont(0.5) WITHIN GROUP (ORDER BY u.first_token_ms)
        FROM models_registry_modelusage u
        JOIN models_registry_registeredmodel m ON m.id = u.model_id
        WHERE u.created_at >= %s GROUP BY m.display_name ORDER BY count(*) DESC
    """
    with connection.cursor() as cursor:
        cursor.execute(sql, [since])
        return [
            {
                "model": name,
                "requests": requests,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "median_first_token_ms": None if median is None else round(median),
            }
            for name, requests, tokens_in, tokens_out, median in cursor.fetchall()
        ]


def _host() -> dict:
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_database_size(current_database())")
        database_bytes = cursor.fetchone()[0]
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "memory_used_bytes": memory.total - memory.available,
        "memory_total_bytes": memory.total,
        "disk_used_bytes": disk.used,
        "disk_total_bytes": disk.total,
        "database_bytes": database_bytes,
    }


def _ping_database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")


def _works(check) -> bool:
    try:
        check()
    except Exception as error:
        log.warning("dependency_check_failed", error=str(error))
        return False
    return True
