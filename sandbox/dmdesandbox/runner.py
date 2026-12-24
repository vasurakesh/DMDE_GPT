"""Starts one container for each script, watches its limits, and removes it."""

import contextlib
import json
import os
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field

import structlog

log = structlog.get_logger("dmdesandbox")
LABEL = "dmdegpt.sandbox"
DOCKER = "/usr/bin/docker"


def _number(name: str, default: int) -> int:
    return int(os.environ.get(name) or default)


@dataclass(frozen=True)
class Limits:
    seconds: int = field(default_factory=lambda: _number("SANDBOX_TIMEOUT_SECONDS", 60))
    memory_mb: int = field(default_factory=lambda: _number("SANDBOX_MEMORY_MB", 512))
    disk_mb: int = field(default_factory=lambda: _number("SANDBOX_DISK_MB", 128))
    cpus: int = field(default_factory=lambda: _number("SANDBOX_CPUS", 1))
    processes: int = field(default_factory=lambda: _number("SANDBOX_PROCESSES", 64))
    output_kb: int = field(default_factory=lambda: _number("SANDBOX_OUTPUT_KB", 256))


@dataclass
class Done:
    exit_code: int
    output: str
    duration_ms: int
    stopped: str = ""


class RunnerError(Exception):
    """The container could not be started. The script is not to blame."""


class Runner:
    def __init__(self, image: str, runtime: str, limits: Limits | None = None, docker=DOCKER):
        self.image, self.runtime, self.limits = image, runtime, limits or Limits()
        self.docker = docker

    def command(self, name: str) -> list[str]:
        """Every wall around a script is in this list."""
        limits = self.limits
        return [
            *(self.docker, "run", "--rm", "--interactive", "--name", name, "--label", LABEL),
            *("--pull", "never", "--runtime", self.runtime, "--log-driver", "none"),
            *("--network", "none", "--read-only", "--cap-drop", "ALL"),
            *("--security-opt", "no-new-privileges:true", "--user", "65534:65534"),
            *("--memory", f"{limits.memory_mb}m", "--memory-swap", f"{limits.memory_mb}m"),
            *("--cpus", str(limits.cpus), "--pids-limit", str(limits.processes)),
            *("--ulimit", "nofile=256:256", "--ulimit", "core=0:0", "--ipc", "none"),
            *("--tmpfs", f"/work:rw,nosuid,nodev,size={limits.disk_mb}m,mode=1777"),
            *("--tmpfs", "/tmp:rw,nosuid,nodev,size=16m,mode=1777"),  # noqa: S108
            self.image,
        ]

    def run(self, job: dict) -> Done:
        name = f"dmdegpt-sandbox-{uuid.uuid4().hex}"
        started = time.monotonic()
        process = subprocess.Popen(  # noqa: S603  No part of the command comes from the job.
            self.command(name),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        stopped, removals = [], []

        def stop(reason: str):
            # On its own thread: Docker cannot remove a container whose output nobody reads.
            if not stopped:
                stopped.append(reason)
                removals.append(threading.Thread(target=self.remove, args=[name], daemon=True))
                removals[0].start()

        seconds = self.limits.seconds
        timer = threading.Timer(seconds, stop, [f"It ran for longer than {seconds} seconds."])
        errors = bytearray()
        feeder = threading.Thread(target=_feed, args=[process.stdin, job], daemon=True)
        listener = threading.Thread(target=_drain, args=[process.stderr, errors], daemon=True)
        timer.start()
        feeder.start()
        listener.start()
        try:
            output, most = bytearray(), self.limits.output_kb * 1024
            while chunk := process.stdout.read1(65536):
                output += chunk[: max(0, most - len(output))]
                if len(output) >= most:
                    stop(f"It wrote more than {self.limits.output_kb} KB.")
            code = process.wait(timeout=30)
        finally:
            timer.cancel()
            for removal in removals:
                removal.join()
            self.remove(name)
            if process.poll() is None:
                process.kill()
        listener.join(timeout=5)
        duration = round((time.monotonic() - started) * 1000)
        # 125 to 127 are the codes of Docker itself, which then also says why.
        if code in (125, 126, 127) and errors and not stopped:
            raise RunnerError(errors.decode(errors="replace")[:500])
        if code == 137 and not stopped:
            stopped.append(f"It needed more than {self.limits.memory_mb} MB of memory.")
        text = output.decode(errors="replace")
        return Done(code, text, duration, stopped[0] if stopped else "")

    def remove(self, name: str):
        try:
            self._docker("rm", "--force", name)
        except subprocess.TimeoutExpired:
            # There is a second try at the end of the run, and one when the runner starts.
            log.error("container_not_removed", container=name)

    def clean_up(self):
        """Containers that a runner left behind when it was stopped."""
        if names := self._docker("ps", "--all", "--quiet", "--filter", f"label={LABEL}").split():
            self._docker("rm", "--force", *names)

    def kernel(self) -> str:
        """What a container of this runner sees as its kernel."""
        name = f"dmdegpt-sandbox-{uuid.uuid4().hex}"
        command = self.command(name)
        command[-1:] = ["--entrypoint", "cat", self.image, "/proc/version"]
        done = subprocess.run(command, capture_output=True, timeout=60, check=False)  # noqa: S603
        return done.stdout.decode(errors="replace")

    def _docker(self, *arguments: str) -> str:
        done = subprocess.run(  # noqa: S603
            [self.docker, *arguments], capture_output=True, timeout=60, check=False
        )
        return done.stdout.decode(errors="replace")


def _feed(pipe, job: dict):
    # A container that has ended no longer reads.
    with contextlib.suppress(OSError):
        pipe.write(json.dumps(job).encode() + b"\n")
        pipe.close()


def _drain(pipe, into: bytearray):
    while chunk := pipe.read1(4096):
        into += chunk[: max(0, 4096 - len(into))]
