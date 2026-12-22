import asyncio
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
import structlog
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from .adapters import EngineError, Finished
from .queue import QueueFull
from .schemas import (
    EmbedRequest,
    EmbedResult,
    GatewayConfig,
    GenerateRequest,
    RerankRequest,
    RerankResult,
    Status,
)
from .state import GatewayState

structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
)
log = structlog.get_logger("dmdegateway")


def _read_token() -> str:
    if path := os.environ.get("GATEWAY_TOKEN_FILE"):
        return Path(path).read_text(encoding="utf-8").strip()
    token = os.environ.get("GATEWAY_TOKEN", "")
    if not token:
        raise RuntimeError("Set GATEWAY_TOKEN or GATEWAY_TOKEN_FILE.")
    return token


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.token = _read_token()
    app.state.gateway = GatewayState()
    probing = asyncio.create_task(app.state.gateway.probe_forever())
    yield
    probing.cancel()
    await app.state.gateway.client.aclose()


# The interactive documentation pages load files from a CDN, so they stay off.
app = FastAPI(title="DMDEGPT Model Gateway", lifespan=lifespan, docs_url=None, redoc_url=None)


def authorized(request: Request, authorization: Annotated[str, Header()] = ""):
    expected = f"Bearer {request.app.state.token}"
    if not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401, "Wrong gateway token.")


def gateway(request: Request) -> GatewayState:
    return request.app.state.gateway


Gateway = Annotated[GatewayState, Depends(gateway)]


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/internal/status", dependencies=[Depends(authorized)])
async def read_status(state: Gateway) -> Status:
    return state.status()


@app.put("/internal/config", dependencies=[Depends(authorized)])
async def put_config(config: GatewayConfig, state: Gateway) -> Status:
    await state.apply(config)
    return state.status()


@app.post("/v1/generate", dependencies=[Depends(authorized)])
async def generate(body: GenerateRequest, state: Gateway) -> StreamingResponse:
    _model(state, body.model_id, "chat")
    return StreamingResponse(_events(state, body), media_type="application/x-ndjson")


@app.post("/v1/embed", dependencies=[Depends(authorized)])
async def embed(body: EmbedRequest, state: Gateway) -> EmbedResult:
    vectors = await _call(
        state, body, "embedding", lambda adapter, model: adapter.embed(model, body.texts)
    )
    if len(vectors) != len(body.texts):
        raise HTTPException(502, "The embedding model returned the wrong number of results.")
    return EmbedResult(vectors=vectors)


@app.post("/v1/rerank", dependencies=[Depends(authorized)])
async def rerank(body: RerankRequest, state: Gateway) -> RerankResult:
    scores = await _call(
        state,
        body,
        "reranking",
        lambda adapter, model: adapter.rerank(model, body.query, body.documents),
    )
    return RerankResult(scores=scores)


def _model(state: GatewayState, model_id: str, role: str):
    if state.version is None:
        raise HTTPException(503, "The AI service is starting. Try again in a few seconds.")
    model = state.models.get(model_id)
    if model is None or model.role != role:
        raise HTTPException(404, "This AI model has been turned off.")
    return model


async def _call(state: GatewayState, body: EmbedRequest | RerankRequest, role: str, work):
    """Wait for a place in the model's queue, then make one request that returns one result."""
    model = _model(state, body.model_id, role)
    started = time.monotonic()
    try:
        async with state.queues[model.id].slot(body.user_id, body.priority):
            result = await work(state.adapters[model.provider_id], model)
    except QueueFull as error:
        raise HTTPException(503, "Too many requests are waiting for this model.") from error
    except EngineError as error:
        log.warning("engine_error", model=model.engine_name, error=str(error))
        raise HTTPException(502, str(error)) from error
    except (httpx.HTTPError, ValueError, KeyError) as error:
        log.warning("engine_unreachable", model=model.engine_name, error=repr(error))
        raise HTTPException(502, "The AI model does not respond. Try again shortly.") from error
    log.info(role, model=model.engine_name, duration_ms=_ms(started))
    return result


async def _events(state: GatewayState, body: GenerateRequest):
    """One JSON object a line: queued, reasoning, content, then done or error.

    When the caller disconnects, Starlette cancels this generator. That closes the request to
    the engine, which stops computing, and frees the place in the queue.
    """
    model = state.models[body.model_id]
    queue = state.queues[model.id]
    adapter = state.adapters[model.provider_id]
    arrived = time.monotonic()
    first_token_ms = None
    try:
        if queue.running >= queue.limit:
            yield _line("queued", position=queue.waiting + 1)
        async with queue.slot(body.user_id, body.priority):
            started = time.monotonic()
            finished = None
            if body.max_temperature is not None:
                cooler = min(model.temperature, body.max_temperature)
                model = model.model_copy(update={"temperature": cooler})
            async for event in adapter.generate(model, body):
                if isinstance(event, Finished):
                    finished = event
                    continue
                if first_token_ms is None:
                    first_token_ms = _ms(started)
                yield _line(event[0], text=event[1])
        if finished is None:
            raise EngineError("The AI model stopped before finishing. Try again.")
        done = {
            "finish_reason": finished.reason,
            "tokens_in": finished.tokens_in,
            "tokens_out": finished.tokens_out,
            "queue_ms": round((started - arrived) * 1000),
            "first_token_ms": first_token_ms,
        }
        log.info("generated", model=model.engine_name, duration_ms=_ms(started), **done)
        yield _line("done", **done)
    except QueueFull:
        yield _line("error", message="Too many people are waiting for this model. Try later.")
    except EngineError as error:
        log.warning("engine_error", model=model.engine_name, error=str(error))
        yield _line("error", message=str(error))
    except (httpx.HTTPError, ValueError) as error:
        log.warning("engine_unreachable", model=model.engine_name, error=repr(error))
        yield _line("error", message="The AI model does not respond. Try again shortly.")


def _line(kind: str, **data) -> str:
    return json.dumps({"type": kind, **data}, ensure_ascii=False) + "\n"


def _ms(start: float) -> int:
    return round((time.monotonic() - start) * 1000)
