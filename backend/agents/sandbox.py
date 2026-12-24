"""Asks the sandbox to run a script. This server never runs one itself."""

import base64
import ssl
from dataclasses import dataclass
from functools import lru_cache

import httpx
import structlog
from django.conf import settings

log = structlog.get_logger(__name__)
NOT_SET_UP = "Scripts cannot run, because no sandbox has been set up."


class SandboxUnavailable(Exception):
    """The message is shown to the person and to the model."""


@dataclass
class Done:
    exit_code: int
    output: str
    duration_ms: int
    stopped: str = ""  # Why, if it reached a limit.


def is_set_up() -> bool:
    return bool(settings.SANDBOX_URL)


@lru_cache(maxsize=1)
def _client() -> httpx.Client:
    # Only the certificate that belongs to the sandbox is trusted, whatever its address is.
    trust = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    trust.minimum_version = ssl.TLSVersion.TLSv1_3
    trust.load_verify_locations(settings.SANDBOX_CERTIFICATE)
    trust.check_hostname = False
    return httpx.Client(
        base_url=settings.SANDBOX_URL,
        headers={"Authorization": f"Bearer {settings.SANDBOX_TOKEN}"},
        verify=trust,
        trust_env=False,
    )


def _ask(method: str, path: str, *, seconds: float, body=None) -> dict:
    if not is_set_up():
        raise SandboxUnavailable(NOT_SET_UP)
    try:
        response = _client().request(
            method, path, json=body, timeout=httpx.Timeout(seconds, connect=5)
        )
    except (httpx.HTTPError, OSError) as error:
        log.warning("sandbox_unreachable", error=repr(error))
        raise SandboxUnavailable("The sandbox does not respond.") from error
    if response.status_code == 503:
        raise SandboxUnavailable("The sandbox is busy. Try again later.")
    if response.status_code != 200:
        log.error("sandbox_refused", status=response.status_code, answer=response.text[:300])
        raise SandboxUnavailable("The sandbox did not accept the script.")
    return response.json()


def health() -> dict:
    return _ask("GET", "/health", seconds=10)


def run(package: dict[str, bytes], script: str, arguments, text: str, files) -> Done:
    """The package is read-only for the script. Files go into the folder that it starts in."""
    body = {
        "package": {path: _encoded(data) for path, data in package.items()},
        "files": {path: _encoded(data) for path, data in files.items()},
        "script": script,
        "arguments": list(arguments),
        "input": text,
    }
    done = _ask("POST", "/run", seconds=settings.SANDBOX_TIMEOUT_SECONDS + 60, body=body)
    return Done(done["exit_code"], done["output"], done["duration_ms"], done["stopped"])


def _encoded(data: bytes) -> str:
    return base64.b64encode(data).decode()
