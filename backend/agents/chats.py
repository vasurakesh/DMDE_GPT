"""Agents in a chat: the answer to a question is a run."""

from dataclasses import dataclass

from rest_framework.exceptions import PermissionDenied, ValidationError

from skills.models import Skill, SkillVersion
from skills.service import note_use

from . import engine
from .models import Agent, Run


@dataclass
class Chosen:
    agent: Agent | None = None
    skill: SkillVersion | None = None


def choose(user, agent_id, skill_id) -> Chosen:
    if "agents.use" not in user.permission_codes:
        raise PermissionDenied("Your account cannot use agents.")
    chosen = Chosen()
    if agent_id:
        chosen.agent = Agent.objects.filter(pk=agent_id, is_enabled=True).first()
        if chosen.agent is None:
            raise ValidationError({"agent": ["This agent is not available."]})
    if skill_id:
        if "skills.use" not in user.permission_codes:
            raise PermissionDenied("Your account cannot use skills.")
        chosen.skill = usable_skill(user, skill_id)
    return chosen


def usable_skill(user, skill_id) -> SkillVersion:
    skill = Skill.objects.visible_to(user).filter(pk=skill_id).first()
    version = skill.version_for(user) if skill else None
    if version is None:
        text = "This skill is not available."
        if skill and skill.latest.status == SkillVersion.Status.PENDING:
            text = "This skill waits for a review. It cannot be used before."
        raise ValidationError({"skill": [text]})
    return version


def chosen_before(user, answer) -> Chosen:
    """For another answer to the same question."""
    before = getattr(answer, "run", None)
    if before is None:
        return choose(user, None, None)
    agent = None if before.options.get("auto") else before.agent_id
    return choose(user, agent, before.skill.skill_id if before.skill else None)


def start(request, answer, chosen: Chosen) -> Run:
    question, conversation = answer.parent, answer.conversation
    run = engine.start(
        request.user,
        request=request,
        kind=Run.Kind.AGENT,
        title=question.content[:200],
        goal=question.content,
        project=conversation.project,
        message=answer,
        agent=chosen.agent,
        skill=chosen.skill,
        model=answer.model,
        sources=question.sources,
        options={
            "auto": chosen.agent is None,
            "skill": chosen.skill is not None,
            "reasoning_level": answer.reasoning_level,
        },
    )
    if chosen.skill is not None:
        note_use(chosen.skill, request.user, run.pk)
    return run
