"""Read settings from the environment, or from a mounted secret file (NAME_FILE)."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

_MISSING = object()


def text(name: str, default=_MISSING) -> str:
    file_path = os.environ.get(f"{name}_FILE")
    if file_path:
        return Path(file_path).read_text(encoding="utf-8").strip()
    value = os.environ.get(name)
    if value is not None and value != "":
        return value
    if default is _MISSING:
        raise ImproperlyConfigured(f"Set {name} or {name}_FILE.")
    return default


def number(name: str, default: int) -> int:
    return int(text(name, str(default)))


def flag(name: str, default: bool) -> bool:
    return text(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def items(name: str, default: str = "") -> list[str]:
    return [part.strip() for part in text(name, default).split(",") if part.strip()]
