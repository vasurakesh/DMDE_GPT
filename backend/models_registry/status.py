"""Gateway status, written by the chat worker and read by the web process.

The web process has no network route to the gateway, so the worker relays what it sees.
"""

import json
import time

from core import valkey

KEY = "gateway:status"
FRESH_SECONDS = 30
_EMPTY = {"gateway_ok": False, "error": "", "providers": [], "models": []}


def encode_status(gateway: dict | None, error: str = "") -> str:
    status = _EMPTY | (gateway or {})
    return json.dumps(
        status | {"gateway_ok": gateway is not None, "error": error, "written_at": time.time()}
    )


def read_status() -> dict:
    raw = valkey.client().get(KEY)
    status = json.loads(raw) if raw else dict(_EMPTY, written_at=0)
    status["fresh"] = time.time() - status["written_at"] < FRESH_SECONDS
    if not status["fresh"]:
        # Old readings must not look like current health.
        return dict(_EMPTY, fresh=False, written_at=status["written_at"])
    return status
