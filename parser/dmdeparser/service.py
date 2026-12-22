"""Watches the job folder. This folder is the parser's only contact with the rest of DMDEGPT.

The ingest worker writes jobs/ID/input and jobs/ID/request.json, and creates jobs/ID/ready last.
A second container, the converter, runs the same program on a folder of its own, for the files that
people make and edit. An export or an import does not wait there behind a long scan.

The parser answers with jobs/ID/output/ and creates jobs/ID/done last. The first line of `done`
is "ok" or "error", and the second line explains an error.
"""

import json
import logging
import multiprocessing
import os
import resource
import time
from pathlib import Path

from . import office
from .blocks import ParseError
from .convert import parse

JOBS = Path(os.environ.get("PARSER_JOBS", "/jobs"))
ALIVE = Path("/tmp/parser-alive")  # noqa: S108
MEMORY_BYTES = int(os.environ.get("PARSER_MEMORY_GB", "8")) * 1024**3
MAX_OUTPUT_FILE = 1024**3
POLL_SECONDS = 0.5

logging.basicConfig(level=logging.INFO, format='{"event": "%(message)s", "level": "%(levelname)s"}')
log = logging.getLogger("dmdeparser")
FAILED = "This file could not be read. It may be damaged."


def handle(folder: Path):
    request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
    output = folder / "output"
    output.mkdir(exist_ok=True)
    try:
        if request.get("task", "parse") != "parse":
            _office(request, folder, output)
            return "ok"
        document = parse(
            folder / "input",
            extension=request["extension"],
            output=output,
            languages=request["languages"],
            max_pages=request["max_pages"],
        )
        text = json.dumps(document.to_dict(), ensure_ascii=False)
        (output / "document.json").write_text(text, encoding="utf-8")
        return "ok"
    except ParseError as error:
        return f"error\n{error}"
    except MemoryError:
        return "error\nThis file needs too much memory to read. Split it into smaller files."
    except Exception as error:
        # The message may quote the document, so only its kind is logged.
        log.error("parse_failed %s: %s", folder.name, type(error).__name__)
        return f"error\n{FAILED}"


def _office(request: dict, folder: Path, output: Path):
    if request["task"] == "import":
        office.load(folder / "input", extension=request["extension"], output=output)
    else:
        office.export(
            json.loads((folder / "input").read_text(encoding="utf-8")),
            kind=request["kind"],
            target=request["format"],
            title=request["title"],
            assets=folder / "assets",
            output=output,
        )


def _child(pipe):
    """Models stay loaded in this process. A file that breaks it does not stop the service."""
    resource.setrlimit(resource.RLIMIT_DATA, (MEMORY_BYTES, MEMORY_BYTES))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT_FILE, MAX_OUTPUT_FILE))
    while True:
        pipe.send(handle(Path(pipe.recv())))


class Child:
    def __init__(self):
        context = multiprocessing.get_context("spawn")
        self.pipe, other = context.Pipe()
        self.process = context.Process(target=_child, args=(other,), daemon=False)
        self.process.start()
        other.close()

    def run(self, folder: Path, timeout: float) -> str:
        self.pipe.send(str(folder))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            ALIVE.touch()
            try:
                if self.pipe.poll(5):
                    return self.pipe.recv()
            except (EOFError, OSError):
                return f"error\n{FAILED}"
            if folder.joinpath("cancel").exists():
                return "error\nStopped."
        return "error\nReading this file took too long, so it was stopped."

    def end(self):
        self.process.kill()
        self.process.join()


def _age(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:  # Its job was cancelled just now.
        return 0


def _next_job() -> Path | None:
    """Claiming renames `ready`, so two parsers never take the same job."""
    for ready in sorted(JOBS.glob("*/ready"), key=_age):
        try:
            ready.rename(ready.with_name("taken"))
        except OSError:
            continue
        return ready.parent
    return None


def main():
    child = Child()
    log.info("started")
    while True:
        ALIVE.touch()
        folder = _next_job()
        if folder is None:
            time.sleep(POLL_SECONDS)
            continue
        started = time.monotonic()
        try:
            timeout = json.loads((folder / "request.json").read_text())["timeout_seconds"]
            result = child.run(folder, timeout)
            if not child.process.is_alive() or result.startswith("error"):
                child.end()  # Its state is not trusted after a failure.
                child = Child()
            (folder / "done.part").write_text(result, encoding="utf-8")
            (folder / "done.part").rename(folder / "done")
        except OSError as error:
            log.error("job_lost %s: %s", folder.name, type(error).__name__)
        log.info("finished %s in %.1f s", folder.name, time.monotonic() - started)


if __name__ == "__main__":
    main()
