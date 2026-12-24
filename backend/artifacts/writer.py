"""Asks a model for text or for JSON of a given shape, while the person can watch and cancel."""

import json
import time

import httpx
import structlog

from knowledge.inference import InferenceError, stream
from models_registry.models import ModelUsage

from .models import StudioJob

log = structlog.get_logger(__name__)
REPORT_SECONDS = 1
UNUSABLE = "The AI model did not give a usable answer. Try again, or choose a larger model."
TOO_LONG = "The AI model reached its limit before it was done. Ask for less, or in smaller parts."


class Cancelled(Exception):
    pass


class Writer:
    """Works for a job of the studio. A run of an agent has a writer of its own, made from this."""

    priority = "interactive"
    level = "fast"

    def __init__(self, job, model):
        self.job, self.model = job, model
        self.reported = 0.0

    def step(self, text: str):
        self._update(step=text[:120], partial="")

    def _update(self, **values):
        self.reported = time.monotonic()
        running = StudioJob.objects.filter(pk=self.job.pk, status=StudioJob.Status.RUNNING)
        if not running.update(**values):
            raise Cancelled

    def text(
        self, messages: list[dict], *, schema=None, temperature=None, show=True, whole=True
    ) -> str:
        """What the model writes. `show` lets the person read along.

        `whole` refuses a text that ended at the model's limit.
        """
        body = {
            "model_id": str(self.model.pk),
            "user_id": str(self.job.user_id),
            "messages": messages,
            "reasoning_level": self.level if self.level in self.model.reasoning else None,
            "max_temperature": temperature,
            "json_schema": schema,
            "priority": self.priority,
        }
        parts, done, began, first = [], None, time.monotonic(), None
        outcome = ModelUsage.Outcome.FAILED
        try:
            for event in stream(body):
                if event["type"] == "content":
                    first = first or time.monotonic()
                    parts.append(event["text"])
                elif event["type"] == "done":
                    done = event
                if time.monotonic() - self.reported > REPORT_SECONDS:
                    self._update(partial="".join(parts) if show else "")
            if done is None:
                raise InferenceError("The AI model stopped before finishing.")
            outcome = ModelUsage.Outcome.COMPLETE
        except httpx.HTTPError as error:
            raise InferenceError("The AI model does not respond.") from error
        except Cancelled:
            outcome = ModelUsage.Outcome.STOPPED
            raise
        finally:
            usage = done or {}
            ModelUsage.objects.create(
                user=self.job.user,
                model=self.model,
                tokens_in=usage.get("tokens_in"),
                tokens_out=usage.get("tokens_out"),
                queue_ms=usage.get("queue_ms"),
                first_token_ms=int((first - began) * 1000) if first else None,
                duration_ms=int((time.monotonic() - began) * 1000),
                outcome=outcome,
            )
        if whole and done["finish_reason"] == "length":
            raise InferenceError(TOO_LONG)
        text = "".join(parts).strip()
        if not text:
            raise InferenceError(UNUSABLE)
        return text

    def data(self, messages: list[dict], schema: dict, *, temperature=None) -> dict:
        """Two attempts, because an engine without grammar support may miss the shape."""
        for attempt in range(2):
            text = self.text(messages, schema=schema, temperature=temperature, show=False)
            try:
                found = json.loads(text[text.index("{") : text.rindex("}") + 1])
                if all(name in found for name in schema["required"]):
                    return found
            except ValueError:
                pass
            log.warning("studio_answer_unusable", job=str(self.job.pk), attempt=attempt)
        raise InferenceError(UNUSABLE)


def shape(**properties) -> dict:
    """The schema of an object in which everything is required."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def rows(items: dict, *, least: int = 1, most: int) -> dict:
    return {"type": "array", "items": items, "minItems": least, "maxItems": most}


def choice(*values) -> dict:
    return {"type": "string", "enum": list(values)}


TEXT = {"type": "string"}
WHOLE = {"type": "integer"}
