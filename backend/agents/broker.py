"""The only way to a tool. It checks, asks, runs and logs, in this order, every time.

The model only makes a proposal. Whether it happens depends on the agent's tools, the skill in
use, the rights of the person, the shape of the arguments and, where something would change, on
the person's answer. Text that the model has read cannot change any of that.
"""

import hashlib
import json
from datetime import timedelta

import jsonschema
import structlog
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException

from accounts.models import User
from artifacts.material import MaterialError
from artifacts.writer import Cancelled
from audit.service import record
from knowledge.inference import InferenceError
from knowledge.parser_client import ParseFailed
from skills.models import SkillVersion
from skills.store import Tampered

from . import sandbox
from .engine import Pause, WaitingFor, mine
from .models import Approval, Step
from .sandbox import SandboxUnavailable
from .tools import TOOLS, Effect, Tool, ToolError, Use

log = structlog.get_logger(__name__)
Status, Decision = Step.Status, Approval.Decision
# A skill brings its own files, so it may always look at them.
WITH_EVERY_SKILL = {"read_skill_file"}


class NotAllowed(Exception):
    """The model reads the reason. It is also logged."""


def active_skill(run) -> SkillVersion | None:
    """The skill that the run was started with, or that its agent chose since."""
    if run.skill_id:
        return run.skill
    if pk := run.state.get("skill"):
        return SkillVersion.objects.filter(pk=pk).select_related("skill").first()
    return None


def readable_files(skill: SkillVersion) -> list[str]:
    """A script that can run is not for reading: small models then guess what it would say."""
    can_run = sandbox.is_set_up() and "run_script" in skill.tools
    kinds = {"text"} if can_run else {"text", "script"}
    return [file["path"] for file in skill.files if file["kind"] in kinds]


def allowed_tools(run) -> list[Tool]:
    """What the model is offered. The same rules are applied again to what it asks for."""
    pointless = _pointless(active_skill(run))
    return [
        tool
        for tool in TOOLS.values()
        if tool.name not in pointless and _obstacle(run, tool, run.user) is None
    ]


def _pointless(skill) -> set[str]:
    """Tools of a skill that can do nothing here. Small models choose them all the same."""
    if skill is None:
        return set()
    without = set() if sandbox.is_set_up() else {"run_script"}
    if not readable_files(skill):
        without.add("read_skill_file")
    return without


def _obstacle(run, tool: Tool, user) -> str | None:
    """Why this run may not use the tool, or None."""
    names = set(run.agent.tools) if run.agent else set()
    skill = active_skill(run)
    if skill is not None:
        # Inside a skill only what it declared, and never more than the agent has.
        names = (names & set(skill.tools)) | WITH_EVERY_SKILL
        if skill.scripts and "run_script" in skill.tools:
            names.add("run_script")
        if tool.name not in names:
            return f"The skill “{skill.skill.name}” does not declare the tool “{tool.name}”."
    if tool.name not in names or (skill is None and tool.name in _ONLY_WITH_SKILL):
        return f"This agent does not have the tool “{tool.name}”."
    missing = [code for code in tool.needs if code not in user.permission_codes]
    if missing:
        return f"The user does not have the right for “{tool.name}”."
    return None


_ONLY_WITH_SKILL = {"read_skill_file", "run_script"}


def digest_of(tool: str, arguments: dict) -> str:
    text = json.dumps([tool, arguments], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def propose(run, writer, name: str, arguments, reason: str = "") -> Step:
    """Take in what the model asks for, and do it if nothing speaks against it."""
    if not mine(run).exists():
        raise Cancelled
    step = Step.objects.create(
        run=run,
        number=run.steps.count() + 1,
        tool=str(name)[:40],
        reason=" ".join(str(reason).split())[:500],
        arguments=arguments if isinstance(arguments, dict) else {"value": arguments},
        status=Status.RUNNING,
    )
    use = Use(run, writer, step)
    try:
        tool = _checked(run, step)
        question = _question_for(tool, use)
    except NotAllowed as error:
        return end(step, Status.REFUSED, str(error))
    except ToolError as error:
        return end(step, Status.FAILED, str(error))
    if question is not None:
        ask(step, *question)
        raise Pause(WaitingFor.APPROVAL)
    return _run(tool, use)


def _checked(run, step) -> Tool:
    """Rights are read from the database each time, because they can change during a run."""
    tool = TOOLS.get(step.tool)
    if tool is None:
        raise NotAllowed(f"There is no tool “{step.tool}”.")
    user = User.objects.get(pk=run.user_id)
    if reason := _obstacle(run, tool, user):
        raise NotAllowed(reason)
    return tool


def _question_for(tool: Tool, use: Use) -> tuple[str, str] | None:
    """Checks and completes the arguments. Gives the question for the person, if one is needed."""
    step = use.step
    try:
        jsonschema.validate(step.arguments, tool.schema)
    except jsonschema.ValidationError as error:
        place = ".".join(map(str, error.absolute_path))
        text = f"The arguments do not fit: {place + ': ' if place else ''}{error.message[:300]}"
        raise ToolError(text) from error
    if tool.prepare is not None:
        step.arguments = tool.prepare(use, step.arguments)
        step.save(update_fields=["arguments", "updated_at"])
    asks = tool.effect == Effect.CHANGE or (
        tool.effect == Effect.CREATE and use.run.project_id is not None
    )
    return tool.ask(use, step.arguments) if asks else None


def ask(step, question: str, preview: str = ""):
    with transaction.atomic():
        Step.objects.filter(pk=step.pk).update(status=Status.ASKING)
        approval = Approval.objects.create(
            step=step,
            question=question[:300],
            preview=preview,
            digest=digest_of(step.tool, step.arguments),
            expires_at=timezone.now() + timedelta(days=settings.APPROVAL_DAYS),
        )
        detail = {"tool": step.tool, "digest": approval.digest, "run": str(step.run_id)}
        record("agents.ask", actor=step.run.user, target=approval, detail=detail)


def go_on(run, writer) -> None:
    """Finish the step that the run stopped in: for an answer, for its parts, or by accident."""
    for step in run.steps.filter(status__in=Step.OPEN).order_by("number"):
        if not mine(run).exists():
            raise Cancelled
        use, tool = Use(run, writer, step), TOOLS.get(step.tool)
        if step.status == Status.ASKING:
            approval = step.approval
            if approval.decision == Decision.PENDING:
                raise Pause(WaitingFor.APPROVAL)
            if approval.decision != Decision.APPROVED:
                late = approval.decision == Decision.EXPIRED
                why = "did not answer in time" if late else "said no"
                end(step, Status.DECLINED, f"The user {why}. Do not try this again.")
                continue
            if approval.digest != digest_of(step.tool, step.arguments):
                end(step, Status.REFUSED, "This is not what the user approved.")
                continue
            try:
                tool = _checked(run, step)
            except NotAllowed as error:
                end(step, Status.REFUSED, str(error))
                continue
            # From here on it counts as begun, so that the approval cannot be used twice.
            Step.objects.filter(pk=step.pk).update(status=Status.RUNNING)
            _run(tool, use)
        elif tool is not None and (tool.effect == Effect.READ):
            _run(tool, use)  # Doing it again does no harm.
        else:
            end(
                step,
                Status.INTERRUPTED,
                "This was interrupted, and it is not known whether it was done. Look before you "
                "try again.",
            )


def _run(tool: Tool, use: Use) -> Step:
    step = use.step
    use.writer.step(tool.title)
    try:
        result = tool.run(use, step.arguments)
    except (ToolError, MaterialError, SandboxUnavailable, Tampered, ParseFailed) as error:
        return end(step, Status.FAILED, str(error))
    except InferenceError as error:
        return end(step, Status.FAILED, f"The AI model could not do this: {error}")
    except APIException as error:
        # The functions of the pages refuse with these, for example for missing rights.
        return end(step, Status.FAILED, _plain(error.detail))
    return end(step, Status.DONE, result.text, result.data)


def _plain(detail) -> str:
    while isinstance(detail, (dict, list)) and detail:
        detail = next(iter(detail.values())) if isinstance(detail, dict) else detail[0]
    return str(detail)


def end(step, status, text: str, data: dict | None = None) -> Step:
    step.status, step.output, step.data = status, text, data or {}
    step.finished_at = timezone.now()
    with transaction.atomic():
        step.save(update_fields=["status", "output", "data", "finished_at", "updated_at"])
        # What was done and by whom. The arguments can hold private text, so only their hash.
        detail = {
            "run": str(step.run_id),
            "tool": step.tool,
            "status": status,
            "digest": digest_of(step.tool, step.arguments),
        }
        if status == Status.REFUSED:
            detail["reason"] = text[:200]
        record(
            "agents.tool",
            actor=step.run.user,
            target=step,
            success=status == Status.DONE,
            detail=detail,
        )
    return step
