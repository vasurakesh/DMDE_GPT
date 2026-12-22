"""The file store: a directory on this server. PostgreSQL holds only paths in it."""

import hashlib
import shutil
import time
from pathlib import Path

from django.conf import settings


def root() -> Path:
    return Path(settings.FILES_DIR)


def original_path(version) -> Path:
    return root() / version.file_path


def parsed_dir(version) -> Path:
    """What the parser made of a version: document.json and pages/NUMBER.webp."""
    return root() / "parsed" / str(version.pk)


def page_image(version, number: int) -> Path:
    return parsed_dir(version) / "pages" / f"{int(number)}.webp"


def save_upload(upload, version_id) -> tuple[str, int, str]:
    """Store an upload. Gives its path in the store, its size and its SHA-256."""
    name = str(version_id)
    relative = f"originals/{name[-2:]}/{name}"
    target = root() / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    try:
        with target.open("xb") as file:
            for chunk in upload.chunks(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
                file.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return relative, size, digest.hexdigest()


def remove_version(version):
    original_path(version).unlink(missing_ok=True)
    shutil.rmtree(parsed_dir(version), ignore_errors=True)


def remove_stale_uploads():
    """Parts of uploads that were interrupted by a crash of the web process."""
    before = time.time() - 24 * 3600
    for item in (root() / "incoming").glob("*"):
        if item.is_file() and item.stat().st_mtime < before:
            item.unlink(missing_ok=True)


def used_bytes() -> int:
    return sum(item.stat().st_size for item in root().rglob("*") if item.is_file())
