"""Translate between the gateway's events and each engine's own API.

An adapter yields ("reasoning", text), ("content", text) and one final Finished.
"""

import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass

import httpx

from .schemas import GenerateRequest, ModelConfig, ProviderConfig


class EngineError(Exception):
    """The engine refused or failed. The message is safe to show to a user."""


@dataclass
class Finished:
    reason: str  # "stop" or "length"
    tokens_in: int | None
    tokens_out: int | None


@dataclass
class ProbeResult:
    installed: list[str]
    loaded: list[dict]


type Event = tuple[str, str] | Finished


class Adapter(ABC):
    def __init__(self, provider: ProviderConfig, client: httpx.AsyncClient):
        self.client = client
        self.base_url = provider.base_url.rstrip("/")

    @abstractmethod
    def generate(self, model: ModelConfig, request: GenerateRequest) -> AsyncIterator[Event]: ...

    @abstractmethod
    async def probe(self) -> ProbeResult: ...

    async def embed(self, model: ModelConfig, texts: list[str]) -> list[list[float]]:
        raise EngineError("This model server cannot compute embeddings.")

    async def rerank(self, model: ModelConfig, query: str, documents: list[str]) -> list[float]:
        raise EngineError("This model server cannot rerank.")

    async def _post(self, path: str, body: dict) -> dict:
        response = await self.client.post(self.base_url + path, json=body)
        if response.status_code != 200:
            raise EngineError(_explain(response.status_code, response.content))
        return response.json()

    async def _lines(self, path: str, body: dict) -> AsyncIterator[str]:
        async with self.client.stream("POST", self.base_url + path, json=body) as response:
            if response.status_code != 200:
                raise EngineError(_explain(response.status_code, await response.aread()))
            async for line in response.aiter_lines():
                if line:
                    yield line

    async def _get(self, path: str) -> dict:
        response = await self.client.get(self.base_url + path, timeout=5)
        response.raise_for_status()
        return response.json()


class OllamaAdapter(Adapter):
    async def generate(self, model, request):
        body = {
            "model": model.engine_name,
            "messages": [m.model_dump() for m in request.messages],
            "stream": True,
            "options": {
                "num_ctx": model.context_tokens,
                "num_predict": model.max_output_tokens,
                "temperature": model.temperature,
            },
        }
        setting = model.reasoning.get(request.reasoning_level or "")
        if setting is not None:
            body["think"] = setting
        if request.json_schema is not None:
            body["format"] = request.json_schema
        async for line in self._lines("/api/chat", body):
            data = json.loads(line)
            if "error" in data:
                raise EngineError("The AI model reported an error while writing.")
            message = data.get("message", {})
            if message.get("thinking"):
                yield "reasoning", message["thinking"]
            if message.get("content"):
                yield "content", message["content"]
            if data.get("done"):
                yield Finished(
                    "length" if data.get("done_reason") == "length" else "stop",
                    data.get("prompt_eval_count"),
                    data.get("eval_count"),
                )

    async def embed(self, model, texts):
        body = {
            "model": model.engine_name,
            "input": texts,
            "truncate": True,
            "options": {"num_ctx": model.context_tokens},
        }
        return (await self._post("/api/embed", body))["embeddings"]

    async def probe(self):
        tags, running = await self._get("/api/tags"), await self._get("/api/ps")
        return ProbeResult(
            installed=[m["name"] for m in tags["models"]],
            loaded=[
                {
                    "name": m["name"],
                    "memory_bytes": m.get("size"),
                    "gpu_memory_bytes": m.get("size_vram"),
                }
                for m in running["models"]
            ],
        )


class VllmAdapter(Adapter):
    """vLLM's OpenAI-compatible API."""

    async def embed(self, model, texts):
        data = await self._post("/v1/embeddings", {"model": model.engine_name, "input": texts})
        return [row["embedding"] for row in sorted(data["data"], key=lambda row: row["index"])]

    async def rerank(self, model, query, documents):
        body = {"model": model.engine_name, "query": query, "documents": documents}
        results = (await self._post("/v1/rerank", body))["results"]
        scores = {row["index"]: row["relevance_score"] for row in results}
        return [scores[index] for index in range(len(documents))]

    async def generate(self, model, request):
        body = {
            "model": model.engine_name,
            "messages": [m.model_dump() for m in request.messages],
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_tokens": model.max_output_tokens,
            "temperature": model.temperature,
        }
        setting = model.reasoning.get(request.reasoning_level or "")
        if isinstance(setting, bool):
            body["chat_template_kwargs"] = {"enable_thinking": setting}
        elif setting is not None:
            body["chat_template_kwargs"] = {"reasoning_effort": setting}
        if request.json_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": request.json_schema},
            }
        reason, usage = None, {}
        async for line in self._lines("/v1/chat/completions", body):
            if not line.startswith("data:"):
                continue
            payload = line.removeprefix("data:").strip()
            if payload == "[DONE]":
                break
            data = json.loads(payload)
            if "error" in data:
                raise EngineError("The AI model reported an error while writing.")
            usage = data.get("usage") or usage
            for choice in data.get("choices", []):
                delta = choice.get("delta") or {}
                # Newer versions send "reasoning", older ones "reasoning_content".
                if thought := delta.get("reasoning") or delta.get("reasoning_content"):
                    yield "reasoning", thought
                if delta.get("content"):
                    yield "content", delta["content"]
                reason = choice.get("finish_reason") or reason
        if reason is not None:
            yield Finished(
                "length" if reason == "length" else "stop",
                usage.get("prompt_tokens"),
                usage.get("completion_tokens"),
            )

    async def probe(self):
        await self.client.get(self.base_url + "/health", timeout=5)
        names = [m["id"] for m in (await self._get("/v1/models"))["data"]]
        loaded = [{"name": n, "memory_bytes": None, "gpu_memory_bytes": None} for n in names]
        return ProbeResult(installed=names, loaded=loaded)


class LlamaCppAdapter(VllmAdapter):
    """llama.cpp's server in router mode, which loads a model when it is first asked for."""

    async def probe(self):
        models = (await self._get("/v1/models"))["data"]
        loaded = [m["id"] for m in models if m.get("status", {}).get("value") == "loaded"]
        return ProbeResult(
            installed=[m["id"] for m in models],
            loaded=[{"name": n, "memory_bytes": None, "gpu_memory_bytes": None} for n in loaded],
        )


ADAPTERS: dict[str, type[Adapter]] = {
    "ollama": OllamaAdapter,
    "vllm": VllmAdapter,
    "llamacpp": LlamaCppAdapter,
}


def same_model(installed: str, wanted: str) -> bool:
    """Ollama lists "name:latest" for a model that was created as "name"."""
    return installed == wanted or installed == f"{wanted}:latest"


def _explain(status: int, body: bytes) -> str:
    text = body[:2000].decode(errors="replace").lower()
    if status == 404:
        return "This AI model is not installed on the server."
    if status in {429, 503}:
        return "The AI model is overloaded. Try again shortly."
    if "context" in text or "too long" in text or "maximum" in text:
        return "This conversation is too long for the selected model."
    if "memory" in text:
        return "The server does not have enough memory for this model."
    return "The AI model could not process this request."
