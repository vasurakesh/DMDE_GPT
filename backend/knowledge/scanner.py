"""ClamAV's INSTREAM command. The scanner is optional, and used when its address is set."""

import socket
import struct
from pathlib import Path

from django.conf import settings

_CHUNK = 256 * 1024


class ScannerError(Exception):
    pass


def find_malware(path: Path) -> str | None:
    """The name of what was found, or None. A scanner that does not answer is an error."""
    try:
        with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), 10) as link:
            link.settimeout(300)
            link.sendall(b"zINSTREAM\0")
            with path.open("rb") as file:
                while chunk := file.read(_CHUNK):
                    link.sendall(struct.pack("!I", len(chunk)) + chunk)
            link.sendall(struct.pack("!I", 0))
            answer = b""
            while not answer.endswith(b"\0") and (part := link.recv(4096)):
                answer += part
    except OSError as error:
        raise ScannerError("The malware scanner does not respond.") from error
    text = answer.rstrip(b"\0").decode(errors="replace")
    if text.endswith(" FOUND"):
        return text.removeprefix("stream: ").removesuffix(" FOUND")
    if text.endswith("OK"):
        return None
    raise ScannerError("The malware scanner could not check this file.")
