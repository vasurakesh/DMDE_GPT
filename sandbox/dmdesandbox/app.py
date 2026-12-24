"""The only door of the sandbox machine. DMDEGPT hands in a script and gets its output."""

import base64
import logging
import os
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path, PurePosixPath
from typing import Annotated

import structlog
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import AfterValidator, BaseModel, Field, model_validator

from .runner import Runner, RunnerError

structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
)
log = structlog.get_logger("dmdesandbox")
MAX_BODY = 64 * 1024 * 1024


def _inside(path: str) -> str:
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or ".." in parts or "\0" in path or len(path) > 300:
        raise ValueError("The path leaves its folder.")
    return path


def _encoded(content: str) -> str:
    base64.b64decode(content, validate=True)
    return content


Files = dict[Annotated[str, AfterValidator(_inside)], Annotated[str, AfterValidator(_encoded)]]


class Job(BaseModel):
    package: Files = Field(max_length=500)
    files: Files = Field(default={}, max_length=20)
    script: str
    arguments: list[Annotated[str, Field(max_length=2000)]] = Field(default=[], max_length=20)
    input: str = Field(default="", max_length=1_000_000)

    @model_validator(mode="after")
    def script_is_in_package(self):
        if self.script not in self.package or not self.script.lower().endswith((".py", ".sh")):
            raise ValueError("The package has no such script.")
        return self


class Outcome(BaseModel):
    exit_code: int
    output: str
    duration_ms: int
    stopped: str


class Health(BaseModel):
    runtime: str


def _token() -> str:
    token = Path(os.environ["SANDBOX_TOKEN_FILE"]).read_text(encoding="utf-8").strip()
    if len(token) < 32:
        raise RuntimeError("The token of the sandbox is too short.")
    return token


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.token = _token()
    app.state.runner = Runner(
        os.environ["SANDBOX_IMAGE"], os.environ.get("SANDBOX_RUNTIME", "runsc")
    )
    app.state.slots = threading.BoundedSemaphore(int(os.environ.get("SANDBOX_SLOTS") or 2))
    app.state.runner.clean_up()
    # Without gVisor a script would talk to the real kernel, so then nothing starts at all.
    if "gvisor" not in app.state.runner.kernel():
        raise RuntimeError("Containers do not run in gVisor. See the installation manual.")
    log.info("sandbox_ready")
    yield
    app.state.runner.clean_up()


app = FastAPI(
    title="DMDEGPT Sandbox", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
)


def authorized(
    request: Request,
    authorization: Annotated[str, Header()] = "",
    content_length: Annotated[int, Header()] = 0,
):
    expected = f"Bearer {request.app.state.token}"
    if not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401, "Wrong token.")
    if content_length > MAX_BODY:
        raise HTTPException(413, "The skill and its files are too large.")


@app.get("/health", dependencies=[Depends(authorized)])
def health() -> Health:
    return Health(runtime="gVisor")


@app.post("/run", dependencies=[Depends(authorized)])
def run(job: Job, request: Request) -> Outcome:
    slots = request.app.state.slots
    if not slots.acquire(timeout=20):
        raise HTTPException(503, "Every place is taken.")
    try:
        done = request.app.state.runner.run(job.model_dump())
    except RunnerError as error:
        log.error("container_failed", error=str(error))
        raise HTTPException(500, "The container did not start.") from error
    finally:
        slots.release()
    log.info(
        "script_ran", exit_code=done.exit_code, duration_ms=done.duration_ms, stopped=done.stopped
    )
    return Outcome(**vars(done))
