"""Queues runs and carries them through: taking, pausing, going on, and picking up lost ones."""

import threading
import time
from contextlib import contextmanager
from datetime import timedelta

import structlog
from django.db import connection, transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from artifacts.material import MaterialError
from artifacts.writer import Cancelled, Writer
from audit.service import record
from chat.models import Message
from chat.service import choose_model
from core.exceptions import Conflict
from knowledge.inference import InferenceError
from knowledge.parser_client import ParseFailed, ParserUnavailable
from knowledge.vectors import VectorStoreError
from projects.models import Project
from skills.store import Tampered

from .models import Approval, Run, Step

log = structlog.get_logger(__name__)
Status, Kind, WaitingFor = Run.Status, Run.Kind, Run.WaitingFor
HEARTBEAT_SECONDS = 15
LOST_AFTER = timedelta(minutes=2)
FORGOTTEN_AFTER = timedelta(minutes=10)
MAX_LOSSES = 3
# One person's work must not fill the queue for everyone. Parts of a run do not count.
MAX_ACTIVE = 5


class Refused(Exception):
    """The run cannot go on. The message is shown to the person."""


class Pause(Exception):
    """The run has to wait, and its worker is free for something else."""

    def __init__(self, waiting_for: str):
        super().__init__(waiting_for)
        self.waiting_for = waiting_for


class RunWriter(Writer):
    """Shows the progress on the run, and notices when it was cancelled or given to another."""

    priority = "agent"

    def __init__(self, run):
        super().__init__(run, run.model)
        self.level = run.options.get("reasoning_level") or "fast"

    def _update(self, **values):
        self.reported = time.monotonic()
        if "step" in values:
            values["step_text"] = values.pop("step")
        if not mine(self.job).update(**values):
            raise Cancelled


def mine(run):
    """The row, as long as this worker is the one that may write to it."""
    return Run.objects.filter(pk=run.pk, status=Status.RUNNING, turn=run.turn)


# --- from a page


def start(user, request=None, **values) -> Run:
    if values.get("parent") is None:
        active = Run.objects.filter(user=user, parent=None, status__in=Run.ACTIVE)
        # What waits for a person takes up no worker.
        if active.exclude(status=Status.WAITING).count() >= MAX_ACTIVE:
            raise Conflict("Wait until some of your running work is done, or cancel it.")
    values["title"] = " ".join(values["title"].split())[:200] or "Untitled"
    with transaction.atomic():
        run = Run.objects.create(user=user, queued_at=timezone.now(), **values)
        detail = {"kind": run.kind, "agent": run.agent.code if run.agent else ""}
        if run.project_id:
            detail["project"] = str(run.project_id)
        if run.skill:
            detail["skill"] = f"{run.skill.skill.name} v{run.skill.number}"
        if run.parent_id:
            detail["part_of"] = str(run.parent_id)
        record("agents.start", request=request, actor=user, target=run, detail=detail)
        _send(run.pk)
    return run


def _send(pk):
    from .tasks import work

    def send():
        try:
            work.delay(str(pk))
        except Exception:
            # The row says that it is queued, and `recover` sends it again.
            log.exception("run_not_sent", run=str(pk))

    transaction.on_commit(send)


def cancel(run, request=None) -> Run:
    """At once for the person. A worker that is busy with it notices at its next step."""
    with transaction.atomic():
        parts = family(run)
        changed = Run.objects.filter(pk__in=parts, status__in=Run.ACTIVE).update(
            status=Status.CANCELLED, waiting_for="", step_text="", finished_at=timezone.now()
        )
        Approval.objects.filter(step__run__in=parts, decision=Approval.Decision.PENDING).update(
            decision=Approval.Decision.DECLINED, decided_at=timezone.now()
        )
        if changed:
            record("agents.cancel", request=request, actor=run.user, target=run)
    run.refresh_from_db()
    if changed and run.message_id:
        _close_message(run, Message.Status.STOPPED, content=run.partial)
    return run


def family(run) -> list:
    found, level = [run.pk], [run.pk]
    while level:
        level = list(Run.objects.filter(parent__in=level).values_list("pk", flat=True))
        found += level
    return found


def decide(user, approval, *, approve: bool, digest: str, request=None) -> Approval:
    """The answer of the person whose run it is. The run goes on by itself."""
    with transaction.atomic():
        approval = (
            Approval.objects.select_for_update(of=("self",))
            .select_related("step__run")
            .get(pk=approval.pk)
        )
        step = approval.step
        if digest != approval.digest:
            raise Conflict("This is not what you were asked. Open it again.")
        is_over = approval.expires_at < timezone.now() or step.run.status not in Run.ACTIVE
        if approval.decision != Approval.Decision.PENDING or is_over:
            raise Conflict("This question is no longer open.")
        approval.decision = Approval.Decision.APPROVED if approve else Approval.Decision.DECLINED
        approval.decided_by, approval.decided_at = user, timezone.now()
        approval.save()
        detail = {"tool": step.tool, "digest": digest, "run": str(step.run_id)}
        action = "agents.approve" if approve else "agents.decline"
        record(action, request=request, actor=user, target=approval, detail=detail)
        wake(step.run_id)
    return approval


def wake(run_id):
    """Something happened that the run may be waiting for. Call it inside of the transaction."""
    Run.objects.filter(pk=run_id).update(signal=F("signal") + 1)
    if Run.objects.filter(pk=run_id, status=Status.WAITING).update(
        status=Status.QUEUED, waiting_for="", queued_at=timezone.now()
    ):
        _send(run_id)


# --- in a worker


def work(run_id):
    taken = Run.objects.filter(pk=run_id, status=Status.QUEUED).update(
        status=Status.RUNNING, heartbeat_at=timezone.now(), turn=F("turn") + 1
    )
    if not taken:
        return  # Cancelled, or taken by another worker.
    run = Run.objects.select_related(
        "user", "agent", "skill__skill", "model", "project", "message__parent", "workflow"
    ).get(pk=run_id)
    structlog.contextvars.bind_contextvars(run=str(run.pk))
    try:
        with _heartbeat(run):
            _check_access(run)
            _set_model(run)
            _handler(run.kind)(run)
        _finish(run, Status.DONE)
    except Pause as pause:
        _pause(run, pause.waiting_for)
    except Cancelled:
        log.info("run_cancelled")
    except (Refused, InferenceError, MaterialError, ParseFailed, Tampered) as error:
        _finish(run, Status.FAILED, error=str(error)[:300])
    except ParserUnavailable:
        _finish(run, Status.FAILED, error="The file converter does not respond.")
    except VectorStoreError:
        _finish(run, Status.FAILED, error="The document search does not respond.")
    except (ValidationError, PermissionDenied) as error:
        log.warning("run_refused", error=str(error)[:300])
        _finish(run, Status.FAILED, error=_plain(error))
    except Exception:
        log.exception("run_failed", kind=run.kind)
        _finish(run, Status.FAILED, error="Something went wrong. Try again.")
    finally:
        structlog.contextvars.unbind_contextvars("run")


def _plain(error) -> str:
    detail = error.detail
    while isinstance(detail, (dict, list)) and detail:
        detail = next(iter(detail.values())) if isinstance(detail, dict) else detail[0]
    return str(detail)[:300]


def _handler(kind):
    from . import analysis, loop, research, workflows

    return {
        Kind.AGENT: loop.run,
        Kind.RESEARCH: research.run,
        Kind.FINDING: research.find,
        Kind.ANALYSIS: analysis.run,
        Kind.WORKFLOW: workflows.run,
    }[kind]


def _check_access(run):
    if "agents.use" not in run.user.permission_codes:
        raise Refused("Your account can no longer use agents.")
    projects = Project.objects.visible_to(run.user)
    if run.project_id and not projects.filter(pk=run.project_id).exists():
        raise Refused("You no longer have access to the project.")


def _set_model(run):
    """Kept for the whole run, so that it does not change while it is paused."""
    model = choose_model(run.model_id, run.project)
    if run.model_id is None:
        mine(run).update(model=model)
    run.model = model


def _pause(run, waiting_for):
    with transaction.atomic():
        paused = mine(run).filter(signal=run.signal)
        if paused.update(status=Status.WAITING, waiting_for=waiting_for, partial="", step_text=""):
            return
        # What it waits for happened while it was still running.
        if mine(run).update(status=Status.QUEUED, queued_at=timezone.now()):
            _send(run.pk)


def _finish(run, status, *, error=""):
    with transaction.atomic():
        values = {"finished_at": timezone.now(), "step_text": "", "partial": "", "error": error}
        if not mine(run).update(status=status, **values):
            return
        record(
            "agents.finish",
            actor=run.user,
            target=run,
            success=status == Status.DONE,
            detail={"kind": run.kind, "status": status} | ({"error": error} if error else {}),
        )
        if run.parent_id:
            wake(run.parent_id)
    if run.message_id and status != Status.DONE:
        _close_message(run, Message.Status.FAILED, error=error)


def _close_message(run, status, **values):
    """An answer that did not come to its end. A complete one is written by the agent."""
    Message.objects.filter(pk=run.message_id, status__in=Message.ACTIVE).update(
        status=status, **values
    )


@contextmanager
def _heartbeat(run):
    stop = threading.Event()

    def beat():
        try:
            while not stop.wait(HEARTBEAT_SECONDS):
                mine(run).update(heartbeat_at=timezone.now())
        finally:
            connection.close()

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()


# --- parts


def hand_out(run, parts: list[dict]) -> list[Run]:
    """Start each part once, however often the run comes back here. Gives them in order."""
    for part in parts:
        if not run.parts.filter(parent_key=part["parent_key"]).exists():
            shared = {
                "parent": run,
                "project": run.project,
                "model": run.model,
                "sources": run.sources,
            }
            start(run.user, **shared | part)
    keys = [part["parent_key"] for part in parts]
    found = {part.parent_key: part for part in run.parts.filter(parent_key__in=keys)}
    return [found[key] for key in keys]


def wait_for(parts: list[Run]):
    if any(part.status in Run.ACTIVE for part in parts):
        raise Pause(WaitingFor.PARTS)


# --- every minute


def recover():
    """Give runs back to the queue whose worker was stopped, or that got lost on the way."""
    now = timezone.now()
    lost = Run.objects.filter(status=Status.RUNNING, heartbeat_at__lt=now - LOST_AFTER)
    for run in lost.select_related("user"):
        if run.losses + 1 >= MAX_LOSSES:
            _finish(run, Status.FAILED, error="This was interrupted several times. Try again.")
            continue
        with transaction.atomic():
            if mine(run).update(
                status=Status.QUEUED, losses=F("losses") + 1, queued_at=now, partial=""
            ):
                log.warning("run_recovered", run=str(run.pk))
                _send(run.pk)
    forgotten = Run.objects.filter(status=Status.QUEUED, queued_at__lt=now - FORGOTTEN_AFTER)
    for pk in list(forgotten.values_list("pk", flat=True)):
        with transaction.atomic():
            if forgotten.filter(pk=pk).update(queued_at=now):
                _send(pk)
    _expire(now)


def _expire(now):
    over = Q(decision=Approval.Decision.PENDING, expires_at__lt=now)
    for approval in Approval.objects.filter(over).select_related("step"):
        with transaction.atomic():
            if Approval.objects.filter(over, pk=approval.pk).update(
                decision=Approval.Decision.EXPIRED, decided_at=now
            ):
                record("agents.expire", target=approval, detail={"tool": approval.step.tool})
                wake(approval.step.run_id)


def purge(before):
    """Forget finished work after a while. Artifacts and chats keep what came out of it."""
    Run.objects.filter(parent=None, message=None, finished_at__lt=before).delete()


def open_steps(run):
    return run.steps.filter(status__in=Step.OPEN).order_by("number")


def retry(run, request=None) -> Run:
    """Go on with a run that failed. What was done before is kept."""
    with transaction.atomic():
        run = Run.objects.select_for_update(of=("self",)).get(pk=run.pk)
        if run.status != Status.FAILED or run.message_id or run.parent_id:
            raise Conflict("This cannot be tried again. Start it anew.")
        run.parts.filter(status__in=[Status.FAILED, Status.CANCELLED]).delete()
        # A question that was answered with no is asked again.
        run.steps.filter(tool="ask_person", status=Step.Status.DECLINED).update(data={})
        run.status, run.error, run.losses = Status.QUEUED, "", 0
        run.queued_at, run.finished_at = timezone.now(), None
        run.save()
        record("agents.retry", request=request, actor=run.user, target=run)
        _send(run.pk)
    return run


def confirm_plan(run, questions: list[str], request=None) -> Run:
    with transaction.atomic():
        run = Run.objects.select_for_update(of=("self",)).get(pk=run.pk)
        if run.status != Status.WAITING or run.waiting_for != WaitingFor.PLAN:
            raise Conflict("This plan is no longer open.")
        run.state = run.state | {"questions": questions, "confirmed": True}
        run.save(update_fields=["state", "updated_at"])
        wake(run.pk)
        record("agents.confirm_plan", request=request, actor=run.user, target=run)
    run.refresh_from_db()
    return run
