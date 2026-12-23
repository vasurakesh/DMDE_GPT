"""Pictures, imported originals and finished exports in the file store.

An artifact has a directory of its own, so that nothing can be left behind when it is erased.
"""

import shutil
from pathlib import Path

from django.conf import settings

from knowledge.files import root

# By their first bytes. Whatever a browser says about a file is not to be believed.
_IMAGES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
    b"GIF87a": "image/gif",
    b"GIF89a": "image/gif",
}


def artifact_dir(artifact_id) -> Path:
    return root() / "artifacts" / str(artifact_id)


def path_of(file) -> Path:
    return artifact_dir(file.artifact_id) / str(file.pk)


def export_path(job_id) -> Path:
    return root() / "exports" / str(job_id)


def import_path(job_id) -> Path:
    return root() / "imports" / str(job_id)


def image_type(head: bytes) -> str | None:
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for magic, kind in _IMAGES.items() if head.startswith(magic)), None)


def write(target: Path, source) -> int:
    """Copy an upload, or a file that is open for reading."""
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with target.open("xb") as file:
            shutil.copyfileobj(source, file, 1024 * 1024)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target.stat().st_size


def names_in(folder: str) -> list[str]:
    path = root() / folder
    return [item.name for item in path.iterdir()] if path.is_dir() else []


def remove(folder: str, name: str):
    path = root() / folder / name
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def too_large(size: int) -> bool:
    return size > settings.MAX_IMAGE_MB * 1024 * 1024
