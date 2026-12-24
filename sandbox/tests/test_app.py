"""What the door lets in. No container starts here."""

import base64

import pytest
from fastapi.testclient import TestClient

from dmdesandbox import app as door
from dmdesandbox.runner import Done, Limits, Runner, RunnerError

TOKEN = "a" * 64
HEAD = {"Authorization": f"Bearer {TOKEN}"}
CODE = base64.b64encode(b"print(1)").decode()


@pytest.fixture
def client(monkeypatch, tmp_path):
    (tmp_path / "token").write_text(TOKEN)
    monkeypatch.setenv("SANDBOX_TOKEN_FILE", str(tmp_path / "token"))
    monkeypatch.setenv("SANDBOX_IMAGE", "image")
    monkeypatch.setattr(Runner, "kernel", lambda self: "Linux version 4.19.0-gvisor")
    monkeypatch.setattr(Runner, "clean_up", lambda self: None)
    monkeypatch.setattr(Runner, "run", lambda self, job: Done(0, job["script"], 5))
    with TestClient(door.app) as client:
        yield client


def job(**changes):
    return {"package": {"a.py": CODE}, "script": "a.py"} | changes


def test_the_token_is_needed(client):
    assert client.get("/health").status_code == 401
    assert client.post("/run", json=job(), headers={"Authorization": "Bearer x"}).status_code == 401
    assert client.get("/health", headers=HEAD).json() == {"runtime": "gVisor"}
    assert client.get("/openapi.json", headers=HEAD).status_code == 404


def test_a_job(client):
    done = client.post("/run", json=job(), headers=HEAD).json()
    assert done == {"exit_code": 0, "output": "a.py", "duration_ms": 5, "stopped": ""}


@pytest.mark.parametrize(
    "wrong",
    [
        {"script": "b.py"},
        {"package": {"../a.py": CODE}, "script": "../a.py"},
        {"package": {"/a.py": CODE}, "script": "/a.py"},
        {"package": {"a.exe": CODE}, "script": "a.exe"},
        {"package": {"a.py": "%%%"}},
        {"files": {"../x": CODE}},
        {"arguments": ["x"] * 21},
    ],
)
def test_jobs_that_are_refused(client, wrong):
    assert client.post("/run", json=job(**wrong), headers=HEAD).status_code == 422


def test_large_jobs_are_refused(client):
    head = HEAD | {"Content-Length": str(door.MAX_BODY + 1)}
    assert client.post("/run", content=b"{}", headers=head).status_code == 413


def test_every_place_is_taken(client, monkeypatch):
    slots = door.app.state.slots
    monkeypatch.setattr(slots, "acquire", lambda timeout: False)
    assert client.post("/run", json=job(), headers=HEAD).status_code == 503


def test_a_container_that_does_not_start(client, monkeypatch):
    def broken(self, job):
        raise RunnerError("no")

    monkeypatch.setattr(Runner, "run", broken)
    assert client.post("/run", json=job(), headers=HEAD).status_code == 500


def test_nothing_starts_without_gvisor(client, monkeypatch):
    monkeypatch.setattr(Runner, "kernel", lambda self: "Linux version 6.8")
    with pytest.raises(RuntimeError, match="gVisor"), TestClient(door.app):
        pass


def test_every_wall_is_in_the_command():
    command = " ".join(Runner("image", "runsc").command("n"))
    for wall in (
        "--runtime runsc",
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "no-new-privileges",
        "--user 65534:65534",
        "--memory 512m --memory-swap 512m",
        "--pids-limit 64",
        "--pull never",
    ):
        assert wall in command
    assert "--volume" not in command
    assert "--privileged" not in command


FAKE_DOCKER = """#!/usr/bin/env python3
import os, pathlib, sys, time
here = pathlib.Path(__file__).parent
if sys.argv[1] == "run":
    while not (here / "removed").exists():
        os.write(1, b"x" * 65536)
    (here / "ended").touch()
else:
    (here / "removed").touch()
    while not (here / "ended").exists():
        time.sleep(0.01)
"""


def test_the_output_is_read_while_the_container_is_removed(tmp_path):
    """Docker waits with the removal until its output was read. Both must not wait."""
    docker = tmp_path / "docker"
    docker.write_text(FAKE_DOCKER)
    docker.chmod(0o755)
    done = Runner("image", "runsc", Limits(output_kb=1), docker=str(docker)).run({})
    assert (done.output, done.stopped) == ("x" * 1024, "It wrote more than 1 KB.")
    assert done.duration_ms < 30_000
