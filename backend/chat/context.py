"""Turn a branch of a conversation into the messages sent to a model."""

from dataclasses import dataclass

from core.tokens import MESSAGE_OVERHEAD, estimate_tokens
from knowledge.grounding import strip_markers

from .models import Message

SYSTEM_PROMPT = (
    "You are DMDEGPT, an AI assistant that runs entirely inside the user's organization. "
    "You have no internet access. Answer in the language the user writes in. Use Markdown, "
    "fenced code blocks with a language name, and $...$ or $$...$$ for mathematics. "
    "If you are not sure of something, say so. Never invent sources or citations. "
    "You cannot save anything for later conversations yourself. If the user asks you to remember "
    "something, tell them to use the Remember button below their message."
)

TUTOR_RULES = """
The user wants to learn and understand, so teach instead of only answering.
- Explain in small steps and plain words, and give a short example.
- End with one question that checks whether the user understood, and wait for the answer.
- When the user answers it, say first whether that is right and why. Then go on, or explain the same
  point in another way.
- For an exercise, give a hint before the solution. Give the solution when the user asks for it.
""".strip()

TOO_LONG = (
    "This message, together with your instructions and those of the project, is too long for the "
    "selected model."
)


@dataclass
class ModelContext:
    messages: list[dict]
    trimmed: bool


class ContextTooLarge(Exception):
    """The newest message alone does not fit the model."""


def branch(message: Message) -> list[Message]:
    """The messages from the start of the conversation down to `message`."""
    by_id = {m.pk: m for m in Message.objects.filter(conversation_id=message.conversation_id)}
    path, current = [], by_id.get(message.pk)
    while current is not None:
        path.append(current)
        current = by_id.get(current.parent_id)
    return path[::-1]


def build(
    question: Message,
    *,
    context_tokens: int,
    reserve: int,
    background: str,
    rules: str = "",
    asked: str | None = None,
) -> ModelContext:
    """Keep the newest messages that fit, and always start on a user message.

    `asked` replaces the text of the question, to send passages from documents along with it.
    """
    system = f"{SYSTEM_PROMPT}\n\n{rules}" if rules else SYSTEM_PROMPT
    if background:
        system += f"\n\n{background}"
    budget = context_tokens - reserve - estimate_tokens(system) - MESSAGE_OVERHEAD
    history = [(m.role, m.content) for m in branch(question) if m.content]
    if asked is not None:
        history = [(role, strip_markers(text)) for role, text in history[:-1]]
        history.append((Message.Role.USER, asked))
    kept: list[tuple[str, str]] = []
    for item in reversed(history):
        budget -= estimate_tokens(item[1]) + MESSAGE_OVERHEAD
        if budget < 0:
            break
        kept.append(item)
    if not kept:
        raise ContextTooLarge
    kept.reverse()
    while kept[0][0] != Message.Role.USER:
        kept.pop(0)
    messages = [{"role": "system", "content": system}]
    messages += [{"role": role, "content": text} for role, text in kept]
    return ModelContext(messages, trimmed=len(kept) < len(history))
