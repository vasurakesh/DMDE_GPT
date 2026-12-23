"""Answers from documents: search first, then answer, then check the citations."""

from dataclasses import dataclass, field

from django.conf import settings
from django.db import transaction

from core.tokens import estimate_tokens
from knowledge import grounding, inference, retrieval
from knowledge.inference import InferenceError
from knowledge.vectors import VectorStoreError
from models_registry.models import RegisteredModel

from . import context
from .models import Citation, Message

# The rest is for the conversation so far, the rules and the question.
PASSAGE_SHARE = 0.75
MIN_PASSAGE_TOKENS = 400
MAX_TEMPERATURE = 0.3  # Facts from documents need no imagination.


class SourcesError(Exception):
    """The message is shown to the person who asked."""


@dataclass
class Prepared:
    request: dict | None = None
    passages: list[retrieval.Passage] = field(default_factory=list)
    is_partial: bool = False
    is_trimmed: bool = False
    answer: str = ""  # Set when there is nothing to send to the model.


def prepare(job) -> Prepared:
    """Runs in a thread of its own, because it waits for the search index and for models."""
    question, user, model = job["question"], job["user"], job["model"]
    project = question.conversation.project
    sources = retrieval.choose(user, **question.sources, inside=project)
    # Rights are read again now. They may have changed since the question was sent.
    if "knowledge.read" not in user.permission_codes or retrieval.nothing_to_search(user, sources):
        return Prepared(answer=NOTHING_READY)
    comparing = question.mode == Message.Mode.COMPARE
    extra = {
        Message.Mode.COMPARE: grounding.COMPARE_RULES,
        Message.Mode.TUTOR: context.TUTOR_RULES,
    }
    rules = "\n\n".join(filter(None, [grounding.RULES, extra.get(question.mode)]))
    background = job["background"].text
    free = model.context_tokens - model.max_output_tokens
    free -= estimate_tokens(context.SYSTEM_PROMPT + rules + background + question.content) + 100
    budget = min(settings.SOURCE_TOKENS, int(free * PASSAGE_SHARE))
    if budget < MIN_PASSAGE_TOKENS:
        raise SourcesError(
            "This model can read too little at once for answers from documents. Choose another."
        )
    try:
        passages, partial = _find(question, user, model, sources, budget, comparing)
    except InferenceError as error:
        raise SourcesError(str(error)) from error
    except VectorStoreError as error:
        raise SourcesError("The document search does not respond. Try again shortly.") from error
    if not passages:
        return Prepared(answer=grounding.NOT_FOUND)
    try:
        built = context.build(
            question,
            context_tokens=model.context_tokens,
            reserve=model.max_output_tokens,
            background=background,
            rules=rules,
            asked=grounding.question_with_passages(question.content, passages),
        )
    except context.ContextTooLarge as error:
        raise SourcesError(context.TOO_LONG) from error
    from .worker import request_for

    request = request_for(job, built.messages) | {"max_temperature": MAX_TEMPERATURE}
    return Prepared(request, passages, partial, built.trimmed)


NOTHING_READY = (
    f"{grounding.NOT_FOUND} None of them is ready to be searched, or you no longer have access."
)


def _find(question, user, model, sources, budget, comparing):
    whole = retrieval.whole_documents(user, sources, budget)
    if whole is not None:
        return whole, False
    if comparing:
        return retrieval.balanced(user, question.content, sources, budget), True
    history = [
        {"role": m.role, "content": grounding.strip_markers(m.content)}
        for m in context.branch(question)[:-1]
    ]
    queries = retrieval.plan_queries(model, user, question.content, history)
    hits = retrieval.search(user, queries, sources)
    return retrieval.passages_from(hits, budget), bool(sources.documents)


def check(prepared: Prepared, answer: str, user):
    """The answer with corrected numbers, and the passage behind each of them."""
    model = inference.default_model(RegisteredModel.Role.RERANKING)
    rerank = None
    if model is not None:

        def rerank(sentence, texts):
            try:
                return inference.rerank(model, sentence, texts, user_id=user.pk)
            except InferenceError:
                return [0.0] * len(texts)

    return grounding.check_citations(answer, prepared.passages, rerank)


def store(job, output) -> dict:
    """Save the citations. Gives the fields of the message that go with them."""
    found = job.get("found")
    if found is None:
        return {}
    if found.answer:
        return {"grounding": Message.Grounding.NOT_FOUND}
    # An answer that was stopped halfway is checked too, but only by its words.
    text, drafts = output.checked or grounding.check_citations(
        output.joined()["content"], found.passages, None
    )
    with transaction.atomic():
        Citation.objects.filter(message=job["id"]).delete()
        Citation.objects.bulk_create(
            Citation(
                message_id=job["id"],
                number=draft.number,
                chunk=draft.part,
                document=draft.passage.document,
                title=draft.passage.document.title,
                heading_path=draft.part.heading_path,
                page=draft.part.page,
                quote=draft.quote,
                score=draft.score,
                is_weak=draft.is_weak,
            )
            for draft in drafts
        )
    if grounding.NOT_FOUND.rstrip(".") in text and not drafts:
        state = Message.Grounding.NOT_FOUND
    elif not drafts:
        state = Message.Grounding.UNCITED
    elif any(draft.is_weak for draft in drafts):
        state = Message.Grounding.WEAK
    else:
        state = Message.Grounding.CITED
    return {
        "content": text,
        "grounding": state,
        "sources_partial": found.is_partial,
        "context_trimmed": found.is_trimmed,
    }
