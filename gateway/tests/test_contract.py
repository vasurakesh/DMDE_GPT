"""What every engine adapter must do, run through the gateway against each engine's format.

A new adapter is ready when it passes this file.
"""

import asyncio
import json

import httpx
import pytest

from dmdegateway.app import app

from .engines import FakeLlamaCpp, FakeOllama, FakeVllm, serve

TOKEN = "only-for-tests"
MESSAGE = {"role": "user", "content": "Hi"}


@pytest.fixture(params=[FakeOllama, FakeVllm, FakeLlamaCpp], ids=lambda c: c.kind)
async def engine(request):
    fake = request.param()
    async with serve(fake.app) as port:
        fake.port = port
        yield fake


@pytest.fixture
async def gateway(engine, monkeypatch):
    monkeypatch.setenv("GATEWAY_TOKEN", TOKEN)
    async with serve(app) as port:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}", headers=headers, timeout=10, trust_env=False
        ) as client:
            await client.put("/internal/config", json=config(engine))
            yield client


def config(engine, **model):
    return {
        "version": "1",
        "providers": [
            {
                "id": "p",
                "name": "Engine",
                "kind": engine.kind,
                "base_url": f"http://127.0.0.1:{engine.port}",
            }
        ],
        "models": [
            {
                "id": "m",
                "provider_id": "p",
                "engine_name": "tiny",
                "context_tokens": 4096,
                "max_output_tokens": 256,
                "max_parallel": 1,
                "temperature": 0.5,
                "reasoning": engine.reasoning,
            }
            | model
        ],
    }


def question(user="u1", **extra):
    return {
        "model_id": "m",
        "user_id": user,
        "messages": [{"role": "user", "content": "Hi"}],
    } | extra


async def generate(client, **extra):
    response = await client.post("/v1/generate", json=question(**extra))
    assert response.status_code == 200, response.text
    return [json.loads(line) for line in response.text.splitlines()]


def joined(events, kind):
    return "".join(e["text"] for e in events if e["type"] == kind)


async def eventually(check):
    async with asyncio.timeout(3):
        while not check():  # noqa: ASYNC110
            await asyncio.sleep(0.02)


async def test_answer_with_reasoning(gateway, engine):
    events = await generate(gateway, reasoning_level="deep")
    assert joined(events, "reasoning") == "Let me think. "
    assert joined(events, "content") == "Hello wörld"
    done = events[-1]
    assert (done["type"], done["finish_reason"]) == ("done", "stop")
    assert (done["tokens_in"], done["tokens_out"]) == (7, 3)
    context, output = engine.limits(engine.requests[0])
    assert context in {4096, None}
    assert output == 256


async def test_answer_without_reasoning(gateway):
    events = await generate(gateway, reasoning_level="fast")
    assert joined(events, "reasoning") == ""
    assert joined(events, "content") == "Hello wörld"


async def test_a_request_can_only_lower_the_temperature(gateway, engine):
    for limit, expected in ((0.2, 0.2), (0.9, 0.5)):
        await generate(gateway, max_temperature=limit)
        sent = engine.requests[-1]
        assert sent.get("options", sent)["temperature"] == expected


async def test_a_request_can_ask_for_json_of_one_shape(gateway, engine):
    schema = {"type": "object", "properties": {"title": {"type": "string"}}}
    await generate(gateway, json_schema=schema)
    assert engine.shape(engine.requests[-1]) == schema
    await generate(gateway)
    assert engine.shape(engine.requests[-1]) is None


async def test_disconnecting_stops_the_engine_and_frees_the_slot(gateway, engine):
    engine.mode = "slow"
    async with gateway.stream("POST", "/v1/generate", json=question()) as response:
        async for _ in response.aiter_lines():
            break
        assert engine.active == 1
    await eventually(lambda: engine.active == 0)
    engine.mode = "ok"
    assert (await generate(gateway))[-1]["type"] == "done"


@pytest.mark.parametrize("mode", ["cut", "error", "missing"])
async def test_failures_are_reported_without_engine_details(gateway, engine, mode):
    engine.mode = mode
    last = (await generate(gateway))[-1]
    assert last["type"] == "error"
    assert "secret" not in last["message"]
    assert (await gateway.get("/internal/status")).json()["models"][0]["running"] == 0


async def test_requests_over_the_limit_wait(gateway, engine):
    results = await asyncio.gather(*(generate(gateway, user_id=f"u{n}") for n in range(4)))
    assert all(events[-1]["type"] == "done" for events in results)
    assert engine.most_active == 1
    assert sum(events[0]["type"] == "queued" for events in results) == 3


async def test_status(gateway):
    status = (await gateway.get("/internal/status")).json()
    assert status["config_version"] == "1"
    assert status["providers"][0]["healthy"]
    assert status["providers"][0]["loaded"]
    assert status["models"] == [{"id": "m", "available": True, "running": 0, "queued": 0}]


async def test_missing_model_is_not_available(gateway, engine):
    body = config(engine, engine_name="other")
    status = (await gateway.put("/internal/config", json=body)).json()
    assert status["models"][0]["available"] is False


async def test_engine_that_does_not_answer(gateway, engine):
    body = config(engine)
    body["providers"][0]["base_url"] = "http://127.0.0.1:1"
    status = (await gateway.put("/internal/config", json=body)).json()
    assert status["providers"][0]["healthy"] is False
    assert (await generate(gateway))[-1]["type"] == "error"


async def test_token_is_required(gateway):
    wrong = {"Authorization": "Bearer nope"}
    assert (await gateway.get("/internal/status", headers=wrong)).status_code == 401
    reply = await gateway.post("/v1/generate", json=question(), headers=wrong)
    assert reply.status_code == 401
    reply = await gateway.put("/internal/config", json={}, headers=wrong)
    assert reply.status_code == 401


async def test_unknown_model(gateway):
    reply = await gateway.post("/v1/generate", json=question(model_id="gone"))
    assert reply.status_code == 404


async def call(client, engine, path, role, **body):
    await client.put("/internal/config", json=config(engine, role=role) | {"version": role})
    return await client.post(path, json={"model_id": "m", "user_id": "u1"} | body)


async def test_embeddings_keep_the_order_of_the_texts(gateway, engine):
    response = await call(gateway, engine, "/v1/embed", "embedding", texts=["a", "abc", "ab"])
    assert response.json() == {"vectors": [[1.0, 1.0], [3.0, 1.0], [2.0, 1.0]]}


async def test_rerank_scores_keep_the_order_of_the_documents(gateway, engine):
    body = {"query": "cat", "documents": ["a dog", "a cat", "a cow"]}
    response = await call(gateway, engine, "/v1/rerank", "reranking", **body)
    if engine.can_rerank:
        assert response.json() == {"scores": [0.0, 1.0, 0.0]}
    else:
        assert response.status_code == 502
        assert response.json()["detail"] == "This model server cannot rerank."


@pytest.mark.parametrize("mode", ["missing", "error"])
async def test_embedding_errors_do_not_leak_engine_details(gateway, engine, mode):
    engine.mode = mode
    response = await call(gateway, engine, "/v1/embed", "embedding", texts=["a"])
    assert response.status_code == 502
    assert "secret" not in response.text


async def test_a_model_only_does_the_job_of_its_role(gateway, engine):
    response = await call(gateway, engine, "/v1/embed", "chat", texts=["a"])
    assert response.status_code == 404
    response = await call(gateway, engine, "/v1/generate", "embedding", messages=[MESSAGE])
    assert response.status_code == 404
