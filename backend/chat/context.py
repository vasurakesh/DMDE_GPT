"""Turn a branch of a conversation into the messages sent to a model."""

from dataclasses import dataclass

from .models import Message

SYSTEM_PROMPT = (
    "You are DMDEGPT, an AI assistant that runs entirely inside the user's organization. "
    "You have no internet access. Answer in the language the user writes in. Use Markdown, "
    "fenced code blocks with a language name, and $...$ or $$...$$ for mathematics. "
    "If you are not sure of something, say so. Never invent sources or citations."
)
_MESSAGE_OVERHEAD = 8


@dataclass
class ModelContext:
    messages: list[dict]
    trimmed: bool


class ContextTooLarge(Exception):
    """The newest message alone does not fit the model."""


def estimate_tokens(text: str) -> int:
    """Err on the high side, because each model has its own tokenizer.

    English averages four to five bytes a token. Scripts that need three bytes a character
    come out near one token a character.
    """
    return len(text.encode()) // 3 + _MESSAGE_OVERHEAD


def branch(message: Message) -> list[Message]:
    """The messages from the start of the conversation down to `message`."""
    by_id = {m.pk: m for m in Message.objects.filter(conversation_id=message.conversation_id)}
    path, current = [], by_id.get(message.pk)
    while current is not None:
        path.append(current)
        current = by_id.get(current.parent_id)
    return path[::-1]


def build(question: Message, *, context_tokens: int, reserve: int, custom: str) -> ModelContext:
    """Keep the newest messages that fit, and always start on a user message."""
    system = SYSTEM_PROMPT
    if custom:
        system += f"\n\nThe user asked you to follow these preferences:\n{custom}"
    budget = context_tokens - reserve - estimate_tokens(system)
    history = [m for m in branch(question) if m.content]
    kept: list[Message] = []
    for item in reversed(history):
        budget -= estimate_tokens(item.content)
        if budget < 0:
            break
        kept.append(item)
    if not kept:
        raise ContextTooLarge
    kept.reverse()
    while kept[0].role != Message.Role.USER:
        kept.pop(0)
    messages = [{"role": "system", "content": system}]
    messages += [{"role": m.role, "content": m.content} for m in kept]
    return ModelContext(messages, trimmed=len(kept) < len(history))
