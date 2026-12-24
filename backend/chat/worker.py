"""The chat worker: takes queued questions, calls the gateway and publishes the answers.

One asyncio process serves many answers at once, because it spends its time waiting for tokens.
"""

import asyncio
import json
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import structlog
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db import close_old_connections
from django.utils import timezone
from redis.exceptions import ResponseError

from core import valkey
from knowledge import search_queue
from models_registry.config import build_gateway_config
from models_registry.models import ModelUsage
from models_registry.status import KEY as STATUS_KEY
from models_registry.status import encode_status

from . import background, context, sourced, streams
from .models import Conversation, Message

log = structlog.get_logger(__name__)

MAX_ATTEMPTS = 2
LOST_AFTER = timedelta(minutes=2)
HEARTBEAT_SECONDS = 10
ABANDONED_MS = 45_000
FLUSH_SECONDS = 0.04
SAVE_SECONDS = 2
CONTROL_SECONDS = 5
HEARTBEAT_FILE = "/tmp/chat-worker-alive"  # noqa: S108


class GenerationError(Exception):
    """A failure with a message that is safe to show to the user."""


def in_db(function):
    """Run a database function in a thread, and give its connection back to the pool."""

    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        finally:
            close_old_connections()

    return sync_to_async(wrapper, thread_sensitive=False)


class ChatWorker:
    def __init__(self):
        self.name = f"{socket.gethostname()}-{os.getpid()}"
        self.valkey = valkey.async_client()
        self.gateway = httpx.AsyncClient(
            base_url=settings.GATEWAY_URL,
            headers={"Authorization": f"Bearer {settings.GATEWAY_TOKEN}"},
            # An answer may wait in the gateway's queue, so only connecting has a short limit.
            timeout=httpx.Timeout(None, connect=5),
            limits=httpx.Limits(max_connections=settings.CHAT_WORKER_CONCURRENCY + 8),
            trust_env=False,
        )
        self.slots = asyncio.Semaphore(settings.CHAT_WORKER_CONCURRENCY)
        self.jobs: dict[str, asyncio.Task] = {}
        self.stopping = asyncio.Event()
        # A document search waits for models for seconds. Its own threads keep it from holding up
        # the short database steps of other answers.
        self.searchers = ThreadPoolExecutor(settings.SEARCH_CONCURRENCY, "search")
        self.searching = asyncio.Semaphore(settings.SEARCH_CONCURRENCY)

    async def run(self):
        try:
            await self.valkey.xgroup_create(streams.JOBS, streams.GROUP, id="0", mkstream=True)
        except ResponseError as error:
            if "BUSYGROUP" not in str(error):
                raise
        log.info("chat_worker_started", worker=self.name)
        loops = [
            asyncio.create_task(self._forever(step))
            for step in (
                self._take_new,
                self._take_search,
                self._take_abandoned,
                self._fail_lost,
                self._heartbeat,
                self._control,
            )
        ]
        await self.stopping.wait()
        for task in loops:
            task.cancel()
        # Unfinished answers stay in the queue, and another worker picks them up.
        for task in self.jobs.values():
            task.cancel()
        await asyncio.gather(*loops, *self.jobs.values(), return_exceptions=True)
        await self.gateway.aclose()
        await self.valkey.aclose()

    async def _forever(self, step):
        while True:
            try:
                await step()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("chat_worker_loop_failed", loop=step.__name__)
                await asyncio.sleep(2)

    # --- queue

    async def _take_new(self):
        async with self.slots:
            pass  # Take nothing from the queue while every slot is busy.
        reply = await self.valkey.xreadgroup(
            streams.GROUP, self.name, {streams.JOBS: ">"}, count=1, block=2000
        )
        for entry_id, fields in reply[0][1] if reply else []:
            await self._start(entry_id, fields)

    async def _take_abandoned(self):
        """Pick up answers whose worker crashed: nobody has refreshed them for a while."""
        _, entries, *_ = await self.valkey.xautoclaim(
            streams.JOBS, streams.GROUP, self.name, min_idle_time=ABANDONED_MS, count=10
        )
        for entry_id, fields in entries:
            if entry_id not in self.jobs:
                await self._start(entry_id, fields)
        await asyncio.sleep(HEARTBEAT_SECONDS)

    async def _fail_lost(self):
        """End answers that are in no queue, for example after Valkey lost its data."""
        waiting = await in_db(_long_active_messages)()
        if waiting:
            queued = {f["message_id"] for _, f in await self.valkey.xrange(streams.JOBS)}
            await in_db(_mark_lost)([pk for pk in waiting if pk not in queued])
        await asyncio.sleep(60)

    async def _take_search(self):
        """Searches from the Knowledge pages, which the web process cannot do itself."""
        await self.searching.acquire()
        taken = None
        try:
            taken = await self.valkey.blpop([search_queue.QUEUE], timeout=2)
        finally:
            if taken is None:
                self.searching.release()
        if taken:
            search = asyncio.create_task(self._in_search_thread(search_queue.handle, taken[1]))
            search.add_done_callback(self._search_done)

    def _search_done(self, search):
        self.searching.release()
        if not search.cancelled() and (error := search.exception()):
            log.error("search_failed", exc_info=error)

    async def _in_search_thread(self, function, *args):
        def work():
            try:
                return function(*args)
            finally:
                close_old_connections()

        return await asyncio.get_running_loop().run_in_executor(self.searchers, work)

    async def _start(self, entry_id, fields):
        await self.slots.acquire()
        self.jobs[entry_id] = asyncio.create_task(self._job(entry_id, fields["message_id"]))

    async def _job(self, entry_id, message_id):
        try:
            await self._answer(message_id)
            await self.valkey.xack(streams.JOBS, streams.GROUP, entry_id)
            await self.valkey.xdel(streams.JOBS, entry_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Not acknowledged, so it is retried after ABANDONED_MS.
            log.exception("chat_job_crashed", message_id=message_id)
        finally:
            self.jobs.pop(entry_id, None)
            self.slots.release()

    async def _heartbeat(self):
        if self.jobs:
            await self.valkey.xclaim(
                streams.JOBS, streams.GROUP, self.name, 0, list(self.jobs), justid=True
            )
        with open(HEARTBEAT_FILE, "w") as file:  # noqa: ASYNC230
            file.write(str(time.time()))
        await asyncio.sleep(HEARTBEAT_SECONDS)

    # --- one answer

    async def _answer(self, message_id):
        job = await in_db(_claim)(message_id)
        if job is None:
            return
        output = _Output(self.valkey, message_id)
        cancel = asyncio.create_task(self._wait_for_cancel(message_id))
        writing = asyncio.create_task(self._generate(job, output))
        try:
            await output.start(retry=job["attempts"] > 1)
            await asyncio.wait({cancel, writing}, return_when=asyncio.FIRST_COMPLETED)
            if not writing.done():
                writing.cancel()
                await asyncio.wait({writing})
                output.finish_as(Message.Status.STOPPED)
            elif not writing.cancelled() and (error := writing.exception()):
                if not isinstance(error, GenerationError):
                    log.error("generation_failed", message_id=message_id, exc_info=error)
                    error = GenerationError("The AI model could not be reached. Try again.")
                output.finish_as(Message.Status.FAILED, str(error))
            else:
                output.finish_as(Message.Status.COMPLETE)
            await output.close(job)
            await self.valkey.delete(streams.cancel_key(message_id))
        finally:
            cancel.cancel()
            writing.cancel()

    async def _wait_for_cancel(self, message_id):
        while not await self.valkey.exists(  # noqa: ASYNC110
            streams.cancel_key(message_id)
        ):
            await asyncio.sleep(0.25)  # The flag lives in Valkey, set by the web process.

    async def _generate(self, job, output):
        if job.get("error"):
            raise GenerationError(job["error"])
        if job["sources"] is not None:
            await output.step("searching")
            job["found"] = await self._search_sources(job)
            if job["found"].answer:
                output.set_text(job["found"].answer)
                return
            job["request"] = job["found"].request
        async with self.gateway.stream("POST", "/v1/generate", json=job["request"]) as response:
            if response.status_code != 200:
                await response.aread()
                raise GenerationError(_gateway_error(response))
            async for line in response.aiter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if event["type"] == "error":
                    raise GenerationError(event["message"])
                await output.add(event)
        if output.usage is None:
            raise GenerationError("The AI model stopped before finishing. Try again.")
        if job["sources"] is not None:
            await output.step("checking")
            output.checked = await self._in_search_thread(
                sourced.check, job["found"], output.joined()["content"], job["user"]
            )

    async def _search_sources(self, job):
        try:
            return await self._in_search_thread(sourced.prepare, job)
        except sourced.SourcesError as error:
            raise GenerationError(str(error)) from error

    # --- gateway configuration and health

    async def _control(self):
        """Send the registry to the gateway when it changed, and publish the gateway's health."""
        try:
            response = await self.gateway.get("/internal/status", timeout=5)
            response.raise_for_status()
            config = await in_db(build_gateway_config)()
            if response.json()["config_version"] != config["version"]:
                response = await self.gateway.put("/internal/config", json=config, timeout=30)
                response.raise_for_status()
            status = encode_status(response.json())
        except httpx.HTTPError as error:
            log.warning("gateway_unreachable", error=repr(error))
            status = encode_status(None, "The gateway does not respond")
        await self.valkey.set(STATUS_KEY, status)
        await asyncio.sleep(CONTROL_SECONDS)


class _Output:
    """Collects an answer, streams it to the browser and saves it now and then."""

    def __init__(self, client, message_id):
        self.valkey = client
        self.message_id = message_id
        self.key = streams.output_key(message_id)
        self.text = {"content": [], "reasoning": []}
        self.waiting = {"content": "", "reasoning": ""}
        self.usage = None
        self.status, self.error = None, ""
        self.started = self.flushed = self.saved = time.monotonic()
        self.first_token_ms = None
        self.checked = None

    async def step(self, name):
        """Tells the browser what is going on while there is no text yet."""
        await self.flush()
        await self.valkey.xadd(self.key, streams.encode("step", step=name))

    def set_text(self, content):
        self.text["content"] = [content]

    async def start(self, *, retry):
        if retry:
            await self.valkey.xadd(self.key, streams.encode("reset"))
        await self.valkey.expire(self.key, streams.ACTIVE_TTL_SECONDS)

    async def add(self, event):
        kind = event["type"]
        if kind in self.text:
            if self.first_token_ms is None:
                self.first_token_ms = _ms_since(self.started)
            self.text[kind].append(event["text"])
            self.waiting[kind] += event["text"]
            if time.monotonic() - self.flushed >= FLUSH_SECONDS:
                await self.flush()
            if time.monotonic() - self.saved >= SAVE_SECONDS:
                await in_db(_save_progress)(self.message_id, self.joined())
                self.saved = time.monotonic()
        elif kind == "queued":
            await self.valkey.xadd(self.key, streams.encode("queued", position=event["position"]))
        elif kind == "done":
            self.usage = event

    async def flush(self):
        for kind, text in self.waiting.items():
            if text:
                await self.valkey.xadd(self.key, streams.encode(kind, text=text))
                self.waiting[kind] = ""
        self.flushed = time.monotonic()

    def joined(self) -> dict:
        return {kind: "".join(parts) for kind, parts in self.text.items()}

    def finish_as(self, status, error=""):
        self.status, self.error = status, error[:300]

    async def close(self, job):
        await self.flush()
        await in_db(_finish)(job, self)
        await self.valkey.xadd(self.key, streams.encode("done"))
        await self.valkey.expire(self.key, streams.FINISHED_TTL_SECONDS)


def _ms_since(start: float) -> int:
    return round((time.monotonic() - start) * 1000)


def _gateway_error(response) -> str:
    try:
        return response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return "The AI model gateway returned an error. Try again."


# --- database steps


def request_for(job, messages) -> dict:
    return {
        "model_id": str(job["model"].pk),
        "user_id": str(job["user"].pk),
        "messages": messages,
        "reasoning_level": job["reasoning_level"] or None,
    }


def _claim(message_id) -> dict | None:
    """Mark the answer as started and gather what the gateway needs. None if already finished."""
    message = (
        Message.objects.select_related(
            "model", "parent", "conversation__user", "conversation__project__owner"
        )
        .filter(pk=message_id, status__in=Message.ACTIVE)
        .first()
    )
    if message is None:
        return None
    message.attempts += 1
    message.status = Message.Status.STREAMING
    conversation, model, question = message.conversation, message.model, message.parent
    user = conversation.user
    known = background.gather(conversation, question.content, model.context_tokens)
    message.instruction = known.instruction
    message.memories.set(known.memories)
    job = {
        "id": message.pk,
        "user": user,
        "model": model,
        "attempts": message.attempts,
        "sources": question.sources,
        "question": question,
        "background": known,
        "reasoning_level": message.reasoning_level,
    }
    if message.attempts > MAX_ATTEMPTS:
        job["error"] = "The answer was interrupted twice. Try again."
    elif not Conversation.objects.visible_to(user).filter(pk=conversation.pk).exists():
        job["error"] = "You no longer have access to this conversation."
    elif question.sources is None:
        try:
            built = context.build(
                question,
                context_tokens=model.context_tokens,
                reserve=model.max_output_tokens,
                background=known.text,
                rules=context.TUTOR_RULES if question.mode == Message.Mode.TUTOR else "",
            )
        except context.ContextTooLarge:
            job["error"] = context.TOO_LONG
        else:
            message.context_trimmed = built.trimmed
            job["request"] = request_for(job, built.messages)
    message.save(update_fields=["attempts", "status", "context_trimmed", "instruction"])
    return job


def _long_active_messages() -> list[str]:
    before = timezone.now() - LOST_AFTER
    # An agent's answer is not in this queue, and may wait for days for its person.
    rows = Message.objects.filter(status__in=Message.ACTIVE, created_at__lt=before, run=None)
    return [str(pk) for pk in rows.values_list("pk", flat=True)]


def _mark_lost(message_ids):
    Message.objects.filter(pk__in=message_ids, status__in=Message.ACTIVE).update(
        status=Message.Status.FAILED, error="The answer was interrupted. Try again."
    )


def _save_progress(message_id, text):
    Message.objects.filter(pk=message_id, status=Message.Status.STREAMING).update(**text)


def _finish(job, output):
    usage = output.usage or {}
    values = output.joined()
    if job["sources"] is not None and output.status != Message.Status.FAILED:
        values |= sourced.store(job, output)
    Message.objects.filter(pk=job["id"]).update(
        **values,
        status=output.status,
        error=output.error,
        hit_length_limit=usage.get("finish_reason") == "length",
    )
    ModelUsage.objects.create(
        user=job["user"],
        model=job["model"],
        message_id=job["id"],
        tokens_in=usage.get("tokens_in"),
        tokens_out=usage.get("tokens_out"),
        queue_ms=usage.get("queue_ms"),
        first_token_ms=output.first_token_ms,
        duration_ms=_ms_since(output.started),
        outcome=output.status,
    )
