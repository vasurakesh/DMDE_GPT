"""Runs inside the disposable container. Unpacks what the runner sent, then starts the script.

The first line of the input is JSON. A container has nothing else to read: no volume, no network,
no variables with secrets. Everything it writes is in memory and is gone when it ends."""

import base64
import json
import os
import subprocess
import sys
import tempfile

INTERPRETERS = {".py": [sys.executable, "-B"], ".sh": ["/bin/sh"]}


def unpack(root: str, files: dict[str, str]):
    os.makedirs(root, exist_ok=True)
    for path, content in files.items():
        target = os.path.join(root, path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as file:
            file.write(base64.b64decode(content))


def main() -> int:
    job = json.loads(sys.stdin.buffer.readline())
    unpack("/work/skill", job["package"])
    unpack("/work/files", job["files"])
    script = os.path.join("/work/skill", job["script"])
    command = [*INTERPRETERS[os.path.splitext(script)[1].lower()], script, *job["arguments"]]
    environment = {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": "/tmp",  # noqa: S108  In memory, and only of this container.
        "LANG": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",
    }
    # A file, because a script may leave a pipe unread and still have children that hold it open.
    with tempfile.TemporaryFile() as given:
        given.write(job["input"].encode())
        given.seek(0)
        done = subprocess.run(  # noqa: S603  This is the purpose of this container.
            command, cwd="/work/files", env=environment, stdin=given, stderr=subprocess.STDOUT
        )
    # A negative code is a signal. 128 and more is how a shell says the same.
    return done.returncode if done.returncode >= 0 else 128 - done.returncode


sys.exit(main())
