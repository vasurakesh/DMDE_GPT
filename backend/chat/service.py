"""Everything that changes a conversation."""

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from audit.service import record
from core import valkey
from core.exceptions import Conflict
from knowledge import retrieval
from knowledge.models import Document, KnowledgeLibrary
from models_registry.models import RegisteredModel
from projects.models import Project

from . import streams
from .models import Conversation, Message
from .reasoning import recommend_level

TITLE_LENGTH = 60


def create_conversation(user, *, is_temporary=False, project=None) -> Conversation:
    if is_temporary and project is not None:
        raise ValidationError({"project": ["A temporary chat cannot be part of a project."]})
    expires = None
    if is_temporary:
        expires = timezone.now() + timedelta(hours=settings.TEMPORARY_CHAT_HOURS)
    return Conversation.objects.create(
        user=user, is_temporary=is_temporary, expires_at=expires, project=project
    )


def choose_model(model_id, project=None) -> RegisteredModel:
    """The model that was asked for, or else the project's, or else the organization's."""
    models = RegisteredModel.objects.filter(
        is_active=True, provider__is_enabled=True, role=RegisteredModel.Role.CHAT
    )
    if model_id:
        model = models.filter(pk=model_id).first()
    else:
        own = models.filter(pk=project.default_model_id).first() if project else None
        model = own or models.filter(is_default=True).first()
    if model is None:
        text = "This model is not available." if model_id else "No AI model has been set up yet."
        raise ValidationError({"model": [text]})
    return model


@transaction.atomic
def ask(
    request,
    conversation,
    *,
    content,
    parent_id,
    model_id,
    level,
    sources=None,
    mode=Message.Mode.ASK,
    agent=None,
    skill=None,
) -> tuple[Message, Message]:
    """Add a question under `parent_id` and queue its answer.

    An agent answers when the mode says so. `agent` and `skill` are ids, and only count then.
    """
    chosen = None
    if mode == Message.Mode.AGENT:
        from agents import chats

        chosen = chats.choose(request.user, agent, skill)
    conversation = _lock(conversation)
    parent = None
    if parent_id is not None:
        parent = conversation.messages.filter(pk=parent_id, role=Message.Role.ASSISTANT).first()
        if parent is None:
            raise ValidationError({"parent": ["This message is not in the conversation."]})
    question = Message.objects.create(
        conversation=conversation,
        parent=parent,
        role=Message.Role.USER,
        content=content,
        sources=check_sources(request.user, sources, conversation.project),
        mode=mode,
    )
    if not conversation.title:
        conversation.title = _title_from(content)
    return question, _queue_answer(request, conversation, question, model_id, level, chosen)


def check_sources(user, sources, project) -> dict | None:
    """Plain lists of ids. The worker checks again who may read what when it searches."""
    if sources is None:
        return None
    if "knowledge.read" not in user.permission_codes:
        raise PermissionDenied("Your account cannot use documents.")
    libraries = KnowledgeLibrary.objects.visible_to(user)
    documents = Document.objects.visible_to(user)
    projects = Project.objects.visible_to(user)
    if project is not None:
        libraries = libraries.of_project(project)
        documents = retrieval.documents_inside(user, project)
        projects = projects.filter(pk=project.pk)
    within = {"libraries": libraries, "documents": documents, "projects": projects}
    for kind, allowed in within.items():
        if len(set(sources[kind])) != allowed.filter(pk__in=sources[kind]).count():
            text = "A chosen source no longer exists."
            if project is not None:
                text = "A chosen source is not part of this project."
            raise ValidationError({"sources": [text]})
    return {kind: [str(pk) for pk in sources[kind]] for kind in within}


@transaction.atomic
def regenerate(request, answer: Message, *, model_id, level) -> Message:
    """Queue another answer to the same question and keep the old one."""
    conversation = _lock(answer.conversation)
    if answer.role != Message.Role.ASSISTANT:
        raise ValidationError({"detail": ["Only an answer can be regenerated."]})
    chosen = None
    if answer.parent.mode == Message.Mode.AGENT:
        from agents import chats

        chosen = chats.chosen_before(request.user, answer)
    return _queue_answer(request, conversation, answer.parent, model_id, level, chosen)


def _lock(conversation) -> Conversation:
    locked = Conversation.objects.select_for_update().get(pk=conversation.pk)
    if locked.messages.filter(status__in=Message.ACTIVE).exists():
        raise Conflict("Wait for the current answer to finish, or stop it first.")
    return locked


def _queue_answer(request, conversation, question, model_id, level, chosen=None) -> Message:
    model = choose_model(model_id, conversation.project)
    if level == "auto":
        level = recommend_level(question.content)
    answer = Message.objects.create(
        conversation=conversation,
        parent=question,
        role=Message.Role.ASSISTANT,
        status=Message.Status.PENDING,
        model=model,
        reasoning_level=level if model.reasoning else "",
    )
    conversation.current_message = answer
    conversation.last_message_at = timezone.now()
    conversation.save()
    # Who asked, when and which model. The text itself is not copied into the audit log.
    record(
        "chat.ask",
        request=request,
        target=conversation,
        detail={
            "message": str(answer.pk),
            "model": model.display_name,
            "documents": question.sources is not None,
        },
    )
    if chosen is not None:
        from agents import chats

        chats.start(request, answer, chosen)
    else:
        transaction.on_commit(lambda: enqueue(answer.pk))
    return answer


def enqueue(message_id):
    try:
        valkey.client().xadd(streams.JOBS, {"message_id": str(message_id)})
    except Exception:
        Message.objects.filter(pk=message_id).update(
            status=Message.Status.FAILED, error="The chat queue is not available. Try again."
        )
        raise


@transaction.atomic
def move_into(request, conversation, project):
    """Only out of the open and into a project, so that no project's content reaches another."""
    if conversation.project_id or conversation.is_temporary:
        raise Conflict("Only a chat that is not part of a project yet can be moved into one.")
    _lock(conversation)
    conversation.project = project
    conversation.save(update_fields=["project", "updated_at"])
    detail = {"project": str(project.pk)}
    record("chat.move", request=request, target=conversation, detail=detail)


def stop(message: Message):
    """Ask the worker to stop. It keeps what was written so far."""
    if message.status not in Message.ACTIVE:
        return
    if run := getattr(message, "run", None):
        from agents import engine

        engine.cancel(run)
    else:
        valkey.client().set(streams.cancel_key(message.pk), "1", ex=streams.ACTIVE_TTL_SECONDS)


def delete(request, conversation: Conversation):
    with transaction.atomic():
        conversation.deleted_at = timezone.now()
        conversation.save(update_fields=["deleted_at"])
        record("chat.delete", request=request, target=conversation)
    for message in conversation.messages.filter(status__in=Message.ACTIVE):
        stop(message)


def _title_from(content: str) -> str:
    line = " ".join(content.split())
    if len(line) <= TITLE_LENGTH:
        return line
    return line[:TITLE_LENGTH].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


def export_markdown(conversation: Conversation, readable: set) -> str:
    """`readable` has the documents that the person may still see."""
    from .context import branch

    parts = [f"# {conversation.title or 'Conversation'}"]
    if conversation.current_message:
        for message in branch(conversation.current_message):
            name = "You" if message.role == Message.Role.USER else "DMDEGPT"
            if message.model:
                name += f" ({message.model.display_name})"
            parts.append(f"## {name}\n\n{message.content}")
            sources = [_source_line(c, readable) for c in message.citations.all()]
            if sources:
                parts.append("Sources:\n\n" + "\n".join(sources))
    return "\n\n".join(parts) + "\n"


def _source_line(citation, readable) -> str:
    if citation.document_id not in readable:
        return f"{citation.number}. No longer available"
    place = [citation.title, *citation.heading_path]
    if citation.page:
        place.append(f"page {citation.page}")
    return f"{citation.number}. {', '.join(place)}" + (" (weak match)" if citation.is_weak else "")
