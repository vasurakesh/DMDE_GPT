"""Names and formats shared by the web process, the chat worker and the browser stream."""

import json

JOBS = "chat:jobs"
GROUP = "chat-workers"
FINISHED_TTL_SECONDS = 600
ACTIVE_TTL_SECONDS = 6 * 3600
TERMINAL = {"done"}


def output_key(message_id) -> str:
    return f"chat:out:{message_id}"


def cancel_key(message_id) -> str:
    return f"chat:cancel:{message_id}"


def encode(kind: str, **data) -> dict:
    return {"type": kind, "data": json.dumps(data, ensure_ascii=False)}


def decode(entry_id: str, fields: dict) -> dict:
    return {"id": entry_id, "type": fields["type"], **json.loads(fields["data"])}
