"""Embeddings and reranking, through the model gateway."""

import json
from functools import lru_cache

import httpx
from django.conf import settings

from models_registry.models import RegisteredModel

EMBED_BATCH = 16


# A person is waiting. The order without the reranker is good enough to go on with.
RERANK_SECONDS = 60


class InferenceError(Exception):
    """The message is safe to show to a person."""


@lru_cache(maxsize=1)
def _client() -> httpx.Client:
    return httpx.Client(
        base_url=settings.GATEWAY_URL,
        headers={"Authorization": f"Bearer {settings.GATEWAY_TOKEN}"},
        trust_env=False,
    )


def _post(path: str, body: dict, *, seconds: float = 900) -> dict:
    try:
        response = _client().post(path, json=body, timeout=httpx.Timeout(seconds, connect=5))
    except httpx.HTTPError as error:
        raise InferenceError("The AI model gateway does not respond.") from error
    if response.status_code != 200:
        try:
            detail = response.json()["detail"]
        except (ValueError, KeyError):
            detail = ""
        raise InferenceError(detail if isinstance(detail, str) and detail else "The model failed.")
    return response.json()


def default_model(role: str) -> RegisteredModel | None:
    return RegisteredModel.objects.filter(
        role=role, is_default=True, is_active=True, provider__is_enabled=True
    ).first()


def embed(model, texts: list[str], *, user_id="", priority="interactive") -> list[list[float]]:
    body = {
        "model_id": str(model.pk),
        "user_id": str(user_id),
        "texts": texts,
        "priority": priority,
    }
    return _post("/v1/embed", body)["vectors"]


def embed_query(model, query: str, *, user_id="") -> list[float]:
    prefix = model.query_prefix.replace("\\n", "\n")
    return embed(model, [prefix + query], user_id=user_id)[0]


def rerank(model, query: str, documents: list[str], *, user_id="") -> list[float]:
    body = {
        "model_id": str(model.pk),
        "user_id": str(user_id),
        "query": query,
        "documents": documents,
    }
    return _post("/v1/rerank", body, seconds=RERANK_SECONDS)["scores"]


def reranker(user):
    """Judges how well texts fit a sentence, or None when no such model is set up."""
    model = default_model(RegisteredModel.Role.RERANKING)
    if model is None:
        return None

    def judge(sentence: str, texts: list[str]) -> list[float]:
        try:
            return rerank(model, sentence, texts, user_id=user.pk)
        except InferenceError:
            return [0.0] * len(texts)

    return judge


def stream(body: dict):
    """The events of an answer, one by one. An answer may wait in the gateway's queue."""
    limits = httpx.Timeout(None, connect=5)
    with _client().stream("POST", "/v1/generate", json=body, timeout=limits) as response:
        if response.status_code != 200:
            raise InferenceError("The AI model did not accept the request.")
        for line in response.iter_lines():
            event = json.loads(line) if line else {"type": ""}
            if event["type"] == "error":
                raise InferenceError(event["message"])
            yield event


def generate(model, messages: list[dict], *, user_id="") -> str:
    """A short answer in one piece, for steps in between that the person does not see."""
    body = {
        "model_id": str(model.pk),
        "user_id": str(user_id),
        "messages": messages,
        "reasoning_level": "fast" if "fast" in model.reasoning else None,
        "max_temperature": 0.3,
    }
    parts, finished = [], False
    try:
        with _client().stream("POST", "/v1/generate", json=body, timeout=120) as response:
            if response.status_code != 200:
                raise InferenceError("The AI model did not accept the request.")
            for line in response.iter_lines():
                event = json.loads(line) if line else {"type": ""}
                if event["type"] == "error":
                    raise InferenceError(event["message"])
                if event["type"] == "content":
                    parts.append(event["text"])
                finished = finished or event["type"] == "done"
    except (httpx.HTTPError, ValueError) as error:
        raise InferenceError("The AI model does not respond.") from error
    if not finished:
        raise InferenceError("The AI model stopped before finishing.")
    return "".join(parts)
