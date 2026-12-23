"""Small HTTP servers that speak the wire formats of Ollama and vLLM."""

import asyncio
import json
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse


def vector(text: str) -> list[float]:
    return [float(len(text)), 1.0]


class Engine:
    """Set `mode` to choose the behavior: ok, slow, cut, error, missing or down."""

    model = "tiny"
    port: int

    def __init__(self):
        self.mode = "ok"
        self.requests: list[dict] = []
        self.active = self.most_active = 0
        self.app = FastAPI()
        self.routes()

    def script(self, thinking: bool):
        if thinking:
            yield "reasoning", "Let me think. "
        yield "content", "Hello"
        yield "content", " wörld"

    async def answer(self, request: Request, media_type: str):
        body = await request.json()
        self.requests.append(body)
        if self.mode == "missing":
            return JSONResponse({"error": "model not found"}, 404)
        return StreamingResponse(self._stream(body), media_type=media_type)

    async def once(self, result: dict):
        if self.mode == "missing":
            return JSONResponse({"error": "secret internal path /root"}, 404)
        if self.mode == "error":
            return JSONResponse({"error": "secret internal path /root"}, 500)
        return result

    async def _stream(self, body):
        self.active += 1
        self.most_active = max(self.active, self.most_active)
        try:
            for kind, text in self.script(self.is_thinking(body)):
                yield self.piece(kind, text)
                await asyncio.sleep(60 if self.mode == "slow" else 0.02)
                if self.mode == "cut":
                    return
                if self.mode == "error":
                    yield self.failure()
                    return
            yield self.end()
        finally:
            self.active -= 1


class FakeOllama(Engine):
    kind = "ollama"
    can_rerank = False
    reasoning = {"fast": False, "deep": True}

    def routes(self):
        @self.app.post("/api/chat")
        async def chat(request: Request):
            return await self.answer(request, "application/x-ndjson")

        @self.app.post("/api/embed")
        async def embed(request: Request):
            body = await request.json()
            return await self.once({"embeddings": [vector(text) for text in body["input"]]})

        @self.app.get("/api/tags")
        async def tags():
            return {"models": [{"name": "tiny:latest"}]}

        @self.app.get("/api/ps")
        async def running():
            return {"models": [{"name": "tiny:latest", "size": 900, "size_vram": 800}]}

    def is_thinking(self, body):
        return body.get("think") is True

    def limits(self, body):
        return body["options"]["num_ctx"], body["options"]["num_predict"]

    def shape(self, body):
        return body.get("format")

    def piece(self, kind, text):
        key = "thinking" if kind == "reasoning" else "content"
        return json.dumps({"message": {"role": "assistant", key: text}, "done": False}) + "\n"

    def failure(self):
        return json.dumps({"error": "secret internal path /root"}) + "\n"

    def end(self):
        data = {"done": True, "done_reason": "stop", "prompt_eval_count": 7, "eval_count": 3}
        return json.dumps({"message": {"role": "assistant", "content": ""}} | data) + "\n"


class FakeVllm(Engine):
    kind = "vllm"
    can_rerank = True
    reasoning = {"fast": "none", "deep": "high"}
    listing = {"id": "tiny"}

    def routes(self):
        @self.app.post("/v1/chat/completions")
        async def chat(request: Request):
            return await self.answer(request, "text/event-stream")

        @self.app.post("/v1/embeddings")
        async def embed(request: Request):
            texts = (await request.json())["input"]
            rows = [{"index": i, "embedding": vector(text)} for i, text in enumerate(texts)]
            return await self.once({"data": rows[::-1]})

        @self.app.post("/v1/rerank")
        async def rerank(request: Request):
            body = await request.json()
            rows = [
                {"index": i, "relevance_score": float(body["query"] in text)}
                for i, text in enumerate(body["documents"])
            ]
            rows.sort(key=lambda row: -row["relevance_score"])  # Real engines answer best first.
            return await self.once({"results": rows})

        @self.app.get("/health")
        async def health():
            return {}

        @self.app.get("/v1/models")
        async def models():
            return {"data": [self.listing]}

    def is_thinking(self, body):
        return body.get("chat_template_kwargs", {}).get("reasoning_effort") == "high"

    def limits(self, body):
        return None, body["max_tokens"]

    def shape(self, body):
        return body.get("response_format", {}).get("json_schema", {}).get("schema")

    def _sse(self, data):
        return f"data: {json.dumps(data)}\n\n"

    def piece(self, kind, text):
        return self._sse({"choices": [{"index": 0, "delta": {kind: text}, "finish_reason": None}]})

    def failure(self):
        return self._sse({"error": {"message": "secret internal path /root"}})

    def end(self):
        return (
            self._sse({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            + self._sse({"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}})
            + "data: [DONE]\n\n"
        )


class FakeLlamaCpp(FakeVllm):
    kind = "llamacpp"
    listing = {"id": "tiny", "status": {"value": "loaded"}}


@asynccontextmanager
async def serve(app):
    """Run an app on a free port, so that streaming and disconnects are real."""
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None
    task = asyncio.create_task(server.serve())
    while not server.started:  # noqa: ASYNC110
        await asyncio.sleep(0.01)
    try:
        yield server.servers[0].sockets[0].getsockname()[1]
    finally:
        server.should_exit = True
        server.force_exit = True
        await task
