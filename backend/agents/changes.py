"""What agents really changed. It comes from the steps, because a model can claim anything."""

from django.db.models import Q

from .models import Step
from .tools import TOOLS, Effect


def detail_of(step) -> str:
    names = ("query", "question", "expression", "name", "path", "title", "request")
    found = next((step.arguments[n] for n in names if step.arguments.get(n)), "")
    if step.tool == "run_script" and (given := step.arguments.get("input")):
        found = f"{found} with “{given}”"
    return " ".join(str(found).split())[:200]


def changes_for(messages) -> dict:
    """For each answer, the steps that made or changed something, or would have."""
    steps = (
        Step.objects.filter(tool__in=[t.name for t in TOOLS.values() if t.effect != Effect.READ])
        .filter(Q(run__message__in=messages) | Q(run__parent__message__in=messages))
        .exclude(status__in=Step.OPEN)
        .select_related("run__parent")
        .defer("output")
        .order_by("created_at")
    )
    found = {}
    for step in steps:
        answer = step.run.message_id or step.run.parent.message_id
        made = step.data.get("artifact") or {}
        found.setdefault(answer, []).append(
            {
                "step": step.pk,
                "title": TOOLS[step.tool].title,
                "detail": detail_of(step) or made.get("title", ""),
                "status": step.status,
            }
        )
    return found
