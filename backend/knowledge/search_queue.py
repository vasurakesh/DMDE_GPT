"""Searches from the Knowledge pages.

The web process has no route to the models. It leaves the question in Valkey, and the chat worker,
which has one, leaves the result.
"""

import json
import uuid

from core import valkey
from core.exceptions import ServiceUnavailable

QUEUE = "knowledge:searches"
WAIT_SECONDS = 90
MAX_WAITING = 200


def ask(
    user, query: str, *, libraries: list, documents: list, projects: list, limit: int
) -> list[dict]:
    client, reply = valkey.client(), f"knowledge:result:{uuid.uuid4().hex}"
    if client.llen(QUEUE) > MAX_WAITING:
        raise ServiceUnavailable("Too many searches are waiting. Try again shortly.")
    client.rpush(
        QUEUE,
        json.dumps(
            {
                "reply": reply,
                "user": str(user.pk),
                "query": query,
                "libraries": [str(pk) for pk in libraries],
                "documents": [str(pk) for pk in documents],
                "projects": [str(pk) for pk in projects],
                "limit": limit,
            }
        ),
    )
    answer = valkey.wait_for(reply, WAIT_SECONDS)
    if answer is None:
        raise ServiceUnavailable("The search took too long. Try again.")
    result = json.loads(answer)
    if error := result.get("error"):
        raise ServiceUnavailable(error)
    return result["hits"]


def handle(raw: str):
    """Runs in the chat worker."""
    from accounts.models import User

    from . import retrieval
    from .inference import InferenceError
    from .vectors import VectorStoreError

    job = json.loads(raw)
    try:
        user = User.objects.get(pk=job["user"], is_active=True)
        sources = retrieval.choose(user, job["libraries"], job["documents"], job["projects"])
        hits = retrieval.search(user, [job["query"]], sources, limit=job["limit"])
        result = {"hits": [{"chunk": str(h.part.pk), "score": h.score} for h in hits]}
    except InferenceError as error:
        result = {"error": str(error)}
    except VectorStoreError:
        result = {"error": "The search index does not respond. Try again shortly."}
    except Exception:
        result = {"error": "The search failed. Try again."}
        raise
    finally:
        client = valkey.client()
        client.rpush(job["reply"], json.dumps(result))
        client.expire(job["reply"], 60)
