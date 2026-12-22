"""Hands a file to the parser container through a shared folder, its only link to the outside."""

import json
import shutil
import time
import uuid
from pathlib import Path

from django.conf import settings


class ParseFailed(Exception):
    """The file cannot be read, and trying again would not help."""


class ParserUnavailable(Exception):
    pass


def parse(source: Path, extension: str, target: Path):
    """Read `source` and put document.json and the page pictures in `target`."""
    timeout = settings.PARSER_TIMEOUT_MINUTES * 60
    folder = Path(settings.PARSER_JOBS_DIR) / uuid.uuid4().hex
    folder.mkdir(parents=True)
    try:
        shutil.copyfile(source, folder / "input")
        request = {
            "extension": extension,
            "languages": settings.OCR_LANGUAGES,
            "max_pages": settings.MAX_PAGES,
            "timeout_seconds": timeout,
        }
        (folder / "request.json").write_text(json.dumps(request), encoding="utf-8")
        (folder / "ready").touch()
        state, _, message = _wait(folder, timeout).partition("\n")
        if state != "ok":
            raise ParseFailed(message.strip()[:300] or "This file could not be read.")
        shutil.rmtree(target, ignore_errors=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(folder / "output", target)
    finally:
        # A parser that is still busy with it sees this and stops.
        (folder / "cancel").touch()
        shutil.rmtree(folder, ignore_errors=True)


def _wait(folder: Path, timeout: float) -> str:
    done, taken = folder / "done", folder / "taken"
    taken_at = None
    while not done.exists():
        time.sleep(0.3)
        if taken_at is None:
            # Waiting in line has no limit of its own: the job's heartbeat shows that it is alive.
            taken_at = time.monotonic() if taken.exists() else None
        elif time.monotonic() - taken_at > timeout + 60:
            raise ParserUnavailable("The document parser does not respond.")
    return done.read_text(encoding="utf-8")
