"""UUIDv7 identifiers: unique, and ordered by creation time so indexes stay compact."""

import os
import time
import uuid

from django.http import Http404


def uuid7() -> uuid.UUID:
    millis = time.time_ns() // 1_000_000
    value = (millis & 0xFFFFFFFFFFFF) << 80 | int.from_bytes(os.urandom(10))
    value = value & ~(0xF << 76) | (0x7 << 76)
    value = value & ~(0x3 << 62) | (0x2 << 62)
    return uuid.UUID(int=value)


def as_uuid(text: str) -> uuid.UUID:
    """An id from the address. What is not an id names nothing."""
    try:
        return uuid.UUID(text)
    except ValueError as error:
        raise Http404 from error
