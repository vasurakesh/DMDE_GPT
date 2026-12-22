"""The chat worker and the browser stream, with a scripted gateway behind them."""

import asyncio
import json
import uuid

import httpx
import pytest
from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.db import connection

from chat import service, streams, worker
from chat.models import Conversation, Message
from core import valkey
from dmdegpt.asgi import application
from models_registry.models import ModelUsage
from models_registry.status import read_status

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db(transaction=True)

DONE = {"type": "done", "finish_reason": "stop", "tokens_in": 5, "tokens_out": 2, "queue_ms": 0}


def text(value, kind="content"):
    return {"type": kind, "text": value}


@pytest.fixture(autouse=True)
def allow_cleanup(transactional_db):
    """These tests commit, and emptying the tables afterwards must get past the audit trigger."""
    yield
    with connection.cursor() as cursor:
        cursor.execute("ALTER TABLE audit_auditlog DISABLE TRIGGER audit_append_only")


class Gateway:
    """Answers the worker's HTTP calls from a list of events. "wait" never ends."""

    def __init__(self, *events):
        self.events = events
        self.requests = []
        self.configs = []
        self.closed = asyncio.Event()

    async def handle(self, request):
        if request.url.path == "/internal/status":
            version = self.configs[-1]["version"] if self.configs else None
            return httpx.Response(200, json=self._status(version))
        if request.url.path == "/internal/config":
            self.configs.append(json.loads(request.content))
            return httpx.Response(200, json=self._status(self.configs[-1]["version"]))
        self.requests.append(json.loads(request.content))
        return httpx.Response(200, content=self._lines())

    def _status(self, version):
        return {"config_version": version, "providers": [], "models": []}

    async def _lines(self):
        try:
            for event in self.events:
                if event == "wait":
                    await asyncio.sleep(60)
                yield json.dumps(event).encode() + b"\n"
        finally:
            self.closed.set()


@pytest.fixture
def run_worker():
    running = []

    async def start(gateway):
        chat_worker = worker.ChatWorker()
        chat_worker.gateway = httpx.AsyncClient(
            base_url="http://gateway", transport=httpx.MockTransport(gateway.handle)
        )
        task = asyncio.create_task(chat_worker.run())
        running.append((chat_worker, task))
        return chat_worker, task

    return start


@pytest.fixture
def question(make_user, model):
    user = make_user(password=PASSWORD)
    chat = Conversation.objects.create(user=user)
    asked = Message.objects.create(conversation=chat, role="user", content="Hello")
    return Message.objects.create(
        conversation=chat,
        parent=asked,
        role="assistant",
        status="pending",
        model=model,
        reasoning_level="deep",
    )


async def wait_until(message, *statuses, seconds=8):
    async with asyncio.timeout(seconds):
        while True:
            await message.arefresh_from_db()
            if message.status in statuses:
                return
            await asyncio.sleep(0.05)


async def stop_worker(started):
    chat_worker, task = started
    chat_worker.stopping.set()
    await task


async def test_answer_is_written_and_counted(question, run_worker):
    gateway = Gateway(text("Hmm", "reasoning"), text("Hel"), text("lo"), DONE)
    started = await run_worker(gateway)
    await sync_to_async(service.enqueue)(question.pk)
    await wait_until(question, "complete")
    assert (question.content, question.reasoning) == ("Hello", "Hmm")
    assert gateway.requests[0]["reasoning_level"] == "deep"
    assert gateway.requests[0]["messages"][-1] == {"role": "user", "content": "Hello"}
    usage = await ModelUsage.objects.aget()
    assert (usage.tokens_in, usage.tokens_out, usage.outcome) == (5, 2, "complete")
    # The worker removes the job just after it has saved the answer.
    async with asyncio.timeout(5):
        while valkey.client().xlen(streams.JOBS):  # noqa: ASYNC110
            await asyncio.sleep(0.02)
    await stop_worker(started)


async def test_stop_keeps_the_text_and_closes_the_gateway_request(question, run_worker):
    gateway = Gateway(text("Partial"), "wait")
    started = await run_worker(gateway)
    await sync_to_async(service.enqueue)(question.pk)
    await wait_until(question, "streaming")
    await asyncio.sleep(0.3)
    await sync_to_async(service.stop)(question)
    await wait_until(question, "stopped", seconds=2)
    assert question.content == "Partial"
    assert gateway.closed.is_set()
    assert (await ModelUsage.objects.aget()).outcome == "stopped"
    await stop_worker(started)


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        ([text("a"), {"type": "error", "message": "Out of memory."}], "Out of memory."),
        ([text("a")], "The AI model stopped before finishing. Try again."),
    ],
)
async def test_failures_are_shown(question, run_worker, events, expected):
    started = await run_worker(Gateway(*events))
    await sync_to_async(service.enqueue)(question.pk)
    await wait_until(question, "failed")
    assert (question.content, question.error) == ("a", expected)
    await stop_worker(started)


async def test_another_worker_takes_over(question, run_worker, monkeypatch):
    monkeypatch.setattr(worker, "ABANDONED_MS", 200)
    monkeypatch.setattr(worker, "HEARTBEAT_SECONDS", 0.1)
    first = await run_worker(Gateway(text("Lost"), "wait"))
    await sync_to_async(service.enqueue)(question.pk)
    await wait_until(question, "streaming")
    await asyncio.sleep(0.5)
    assert question.attempts == 1  # The heartbeat kept the job, though it is past the limit.
    await stop_worker(first)  # Stops without finishing the answer, as a crash would.
    second = await run_worker(Gateway(text("Whole answer"), DONE))
    await wait_until(question, "complete")
    assert (question.content, question.attempts) == ("Whole answer", 2)
    await stop_worker(second)


async def test_lost_answers_are_ended(question, run_worker, monkeypatch):
    monkeypatch.setattr(worker, "LOST_AFTER", worker.timedelta(0))
    started = await run_worker(Gateway())
    await wait_until(question, "failed")
    await stop_worker(started)


async def test_configuration_and_status_are_relayed(model, run_worker):
    gateway = Gateway()
    started = await run_worker(gateway)
    async with asyncio.timeout(5):
        while not (await sync_to_async(read_status)())["gateway_ok"]:  # noqa: ASYNC110
            await asyncio.sleep(0.05)
    assert [m["engine_name"] for m in gateway.configs[0]["models"]] == ["tiny"]
    await stop_worker(started)


# --- browser stream


@sync_to_async
def _cookies(username):
    from rest_framework.test import APIClient

    client = APIClient()
    data = {"username": username, "password": PASSWORD}
    assert client.post("/api/auth/login", data, format="json").status_code == 200
    return "; ".join(f"{k}={v.value}" for k, v in client.cookies.items())


async def _connect(message, username="ana", query="", origin="http://localhost"):
    headers = [(b"origin", origin.encode())]
    if username:
        headers.append((b"cookie", (await _cookies(username)).encode()))
    socket = WebsocketCommunicator(application, f"/ws/messages/{message.pk}{query}", headers)
    connected, _ = await socket.connect()
    return socket, connected


async def _read_all(socket):
    events = []
    while not events or events[-1]["type"] != "final":
        events.append(await socket.receive_json_from(timeout=8))
    return events


async def test_browser_receives_the_stream(question, run_worker):
    socket, _ = await _connect(question)
    started = await run_worker(Gateway(text("Hel"), text("lo"), DONE))
    await sync_to_async(service.enqueue)(question.pk)
    events = await _read_all(socket)
    assert "".join(e["text"] for e in events if e["type"] == "content") == "Hello"
    assert events[-1]["message"]["status"] == "complete"
    assert events[-1]["message"]["content"] == "Hello"
    await stop_worker(started)


async def test_reconnecting_continues_after_the_last_entry(question):
    key = streams.output_key(question.pk)
    client = valkey.client()
    first = client.xadd(key, streams.encode("content", text="seen"))
    client.xadd(key, streams.encode("content", text="missed"))
    client.xadd(key, streams.encode("done"))
    socket, _ = await _connect(question, query=f"?after={first}")
    events = await _read_all(socket)
    assert [e.get("text") for e in events[:-1]] == ["missed"]


async def test_finished_answers_come_from_the_database(question):
    await Message.objects.filter(pk=question.pk).aupdate(status="complete", content="Old")
    socket, _ = await _connect(question)
    events = await _read_all(socket)
    assert events[0]["message"]["content"] == "Old"


@pytest.mark.parametrize("username", ["bo", None])
async def test_others_cannot_listen(question, make_user, username):
    await sync_to_async(make_user)("bo", "super_admin", PASSWORD)
    socket, _ = await _connect(question, username)
    closed = await socket.receive_output(timeout=5)
    assert (closed["type"], closed["code"]) == ("websocket.close", 4404)


async def test_other_websites_cannot_connect(question):
    _, connected = await _connect(question, origin="https://evil.example")
    assert not connected


def test_waiting_for_a_slow_model_does_not_break_the_stream():
    async def wait():
        client = valkey.async_client()
        try:
            return await client.xread({f"test:{uuid.uuid4().hex}": "0"}, block=5500)
        finally:
            await client.aclose()

    assert not asyncio.run(wait())
