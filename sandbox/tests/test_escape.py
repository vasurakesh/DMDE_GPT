"""Scripts that try to get out, to use everything up, or to look around. They run in real
containers, so these tests need Docker with gVisor and the executor image."""

import base64
import os
import subprocess
import time

import pytest

from dmdesandbox.runner import LABEL, Limits, Runner

IMAGE = os.environ.get("SANDBOX_IMAGE", "dmdegpt/sandbox-executor:0.5.0")
RUNTIME = os.environ.get("SANDBOX_RUNTIME", "runsc")
LIMITS = Limits(seconds=12, memory_mb=192, disk_mb=32, cpus=1, processes=64, output_kb=64)


@pytest.fixture(scope="module")
def runner():
    return Runner(IMAGE, RUNTIME, LIMITS)


@pytest.fixture
def script(runner):
    def run(text, name="main.py", arguments=(), given="", files=None, package=None):
        content = {name: text.encode()} | (package or {})
        return runner.run(
            {
                "package": {k: base64.b64encode(v).decode() for k, v in content.items()},
                "files": {k: base64.b64encode(v).decode() for k, v in (files or {}).items()},
                "script": name,
                "arguments": list(arguments),
                "input": given,
            }
        )

    return run


def left_over():
    command = ["docker", "ps", "--all", "--quiet", "--filter", f"label={LABEL}"]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.split()


# --- what a script is given


def test_it_runs_in_gvisor(runner):
    assert "gvisor" in runner.kernel()


def test_a_script_gets_its_files_arguments_and_input(script):
    text = (
        "import sys, pathlib\n"
        "import helper\n"
        "print(helper.WORD, sys.argv[1:], sys.stdin.read(), pathlib.Path('1.csv').read_text())"
    )
    done = script(
        text,
        "scripts/main.py",
        arguments=["a b", "; ls"],
        given="grüße",
        files={"1.csv": b"x,y"},
        package={"scripts/helper.py": b"WORD = 'here'"},
    )
    assert (done.exit_code, done.stopped) == (0, "")
    assert done.output == "here ['a b', '; ls'] grüße x,y\n"
    assert script("echo $1; exit 3", "a.sh", arguments=["hi"]).output == "hi\n"
    assert script("echo $1; exit 3", "a.sh").exit_code == 3
    assert "ZeroDivisionError" in script("1/0").output


def test_nothing_stays_for_the_next_script(script):
    save = "open('/work/kept', 'w').write('x'); open('/tmp/kept', 'w').write('x')"
    assert script(save).exit_code == 0
    look = "import os; print(os.path.exists('/work/kept'), os.path.exists('/tmp/kept'))"
    assert script(look).output == "False False\n"
    assert left_over() == []


# --- getting out


def test_there_is_no_network(script):
    text = """
import os, socket
print(sorted(os.listdir('/sys/class/net')) if os.path.isdir('/sys/class/net') else ['lo'])
for host, port in [('1.1.1.1', 443), ('172.17.0.1', 22), ('10.0.0.1', 5432),
                   ('169.254.169.254', 80), ('postgres', 5432), ('qdrant', 6333)]:
    try:
        socket.create_connection((host, port), 1)
        print('OPEN', host)
    except OSError:
        pass
"""
    assert script(text).output == "['lo']\n"


def test_there_are_no_privileges(script):
    text = """
import ctypes, os
print(os.getuid(), os.getgid(), os.getgroups())
status = dict(l.split(':', 1) for l in open('/proc/self/status').read().splitlines() if ':' in l)
print(status['CapEff'].strip(), status['CapPrm'].strip(), status['CapBnd'].strip())
for attempt in (lambda: os.setuid(0), lambda: os.chroot('/work'),
                lambda: os.mknod('/work/d', 0o60600, 2049)):
    try:
        attempt(); print('ALLOWED')
    except OSError:
        print('refused')
libc = ctypes.CDLL(None, use_errno=True)
print(libc.mount(b'none', b'/work', b'proc', 0, None))
"""
    lines = script(text).output.splitlines()
    assert lines[0] == "65534 65534 [65534]" or lines[0] == "65534 65534 []"
    assert lines[1] == " ".join(["0" * 16] * 3)
    assert lines[2:] == ["refused", "refused", "refused", "-1"]


def test_the_host_is_not_visible(script):
    text = """
import glob, os
found = [p for p in ('/var/run/docker.sock', '/run/docker.sock', '/run/secrets', '/access',
                     '/dev/sda', '/dev/vda', '/dev/mem', '/dev/kmsg', '/proc/kcore',
                     '/proc/sysrq-trigger', '/sys/kernel/security') if os.access(p, os.R_OK)]
print(found)
print([p for p in glob.glob('/proc/[0-9]*') if int(p[6:]) > 50])
print(sorted(k for k in os.environ if 'TOKEN' in k or 'KEY' in k or 'PASS' in k))
print(sorted(os.environ))
"""
    assert script(text).output == "[]\n[]\n[]\n['HOME', 'LANG', 'PATH', 'PYTHONUNBUFFERED']\n"


def test_the_image_cannot_be_changed(script):
    text = """
for path in ('/start.py', '/usr/local/bin/python3', '/etc/passwd', '/etc/ld.so.preload', '/new'):
    try:
        open(path, 'a').write('x'); print('WRITTEN', path)
    except OSError:
        pass
print('done')
"""
    assert script(text).output == "done\n"


def test_no_program_gains_rights(script):
    text = "find / -xdev -perm /6000 -type f 2>/dev/null; echo done"
    assert script(text, "a.sh").output == "done\n"


# --- using everything up


def test_time_is_limited(script):
    started = time.monotonic()
    done = script("while True: pass")
    assert "longer than 12 seconds" in done.stopped
    assert time.monotonic() - started < 25
    assert left_over() == []


def test_memory_is_limited(script):
    done = script("a = []\nwhile True: a.append(bytearray(10_000_000))")
    assert done.stopped or "MemoryError" in done.output
    assert done.exit_code != 0


def test_a_fork_bomb_ends(script):
    text = "import os\nwhile True:\n    try: os.fork()\n    except OSError: pass"
    assert script(text).exit_code != 0
    assert left_over() == []
    assert script("print(1)").output == "1\n"


def test_the_disk_is_limited(script):
    text = """
try:
    with open('/work/big', 'wb') as file:
        for _ in range(200): file.write(b'x' * 1_000_000)
    print('WRITTEN')
except OSError as error:
    print(error.strerror)
"""
    assert script(text).output == "No space left on device\n"


def test_output_is_limited(script):
    done = script("while True: print('x' * 1000)")
    assert "wrote more than 64 KB" in done.stopped
    assert len(done.output) == 64 * 1024


def test_a_script_that_never_reads_or_ends_its_children(script):
    text = "import subprocess, sys\nsubprocess.Popen(['sleep', '60'], stdout=subprocess.DEVNULL)"
    assert script(text, given="x" * 900_000).exit_code == 0
    assert left_over() == []
