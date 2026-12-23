"""The studio's use of the converter container, which reads and makes files without a network."""

import json
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings

from knowledge.parser_client import ParseFailed, exchange, parse

from . import store

IMPORTS = {
    "document": ["docx", "doc", "odt", "md", "txt", "pdf"],
    "slides": ["pptx", "ppt", "odp"],
    "sheet": ["xlsx", "xls", "ods", "csv", "tsv"],
}
EXPORTS = {
    "document": ["docx", "pdf", "md", "txt"],
    "slides": ["pptx", "pdf"],
    "sheet": ["xlsx", "csv", "pdf"],
    "dashboard": ["xlsx", "pdf"],
    "cards": ["docx", "pdf", "csv"],
    "quiz": ["docx", "pdf"],
}
MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
    "md": "text/markdown; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
}


def kind_for(extension: str) -> str | None:
    return next((kind for kind, known in IMPORTS.items() if extension in known), None)


def escaped(text: str) -> str:
    """Plain text for Markdown. Signs that would mean something there keep their place."""
    return re.sub(r"([\\`*_\[\]<>#|~])", r"\\\1", text)


def _timeout() -> int:
    return settings.CONVERTER_TIMEOUT_MINUTES * 60


@contextmanager
def _file_with(text: str):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "text"
        path.write_text(text, encoding="utf-8")
        yield path


def to_document(markdown: str) -> dict:
    with _file_with(markdown) as path:
        return load(path, "md")[0]


def load(path: Path, extension: str) -> tuple[dict, dict[str, bytes]]:
    """The content of a file, and its pictures under the names that the content uses."""
    if extension == "pdf":
        return _load_pdf(path), {}
    request = {"task": "import", "extension": extension}
    with exchange(settings.CONVERTER_JOBS_DIR, request, {"input": path}, _timeout()) as output:
        content = json.loads(_read(output / "content.json", settings.MAX_ARTIFACT_MB))
        names = [item.name for item in (output / "assets").iterdir()]
        return content, {n: _read(output / "assets" / n, settings.MAX_IMAGE_MB) for n in names}


def _read(path: Path, most_mb: int) -> bytes:
    # The converter handles files from anyone, so its answer is not trusted either.
    if path.is_symlink() or not path.is_file():
        raise ParseFailed("This file could not be read.")
    if path.stat().st_size > most_mb * 1024 * 1024:
        raise ParseFailed("This file is too large to edit here.")
    return path.read_bytes()


def _load_pdf(path: Path) -> dict:
    """The text of a PDF as something to edit. Its exact look stays in the original file."""
    with tempfile.TemporaryDirectory() as folder:
        parse(path, "pdf", Path(folder) / "parsed", jobs=settings.CONVERTER_JOBS_DIR)
        document = json.loads(
            _read(Path(folder) / "parsed" / "document.json", settings.MAX_ARTIFACT_MB)
        )
    lines = []
    for block in document["blocks"]:
        text = block["text"].strip()
        if not text:
            continue
        if block["type"] == "heading":
            text = f"{'#' * min(4, block.get('level') or 1)} {escaped(' '.join(text.split()))}"
        elif block["type"] == "list":
            text = f"- {escaped(' '.join(text.split()))}"
        elif block["type"] == "code":
            text = f"~~~~\n{text}\n~~~~"
        elif block["type"] != "table":
            text = escaped(text).replace("\n", "  \n")
        lines.append(text)
    if not lines:
        raise ParseFailed("No text was found in this PDF.")
    return to_document("\n\n".join(lines))


def export(content: dict, *, kind: str, target: str, title: str, files, to: Path):
    """Write a file. `files` are the pictures of the artifact."""
    given = {f"assets/{file.pk}": store.path_of(file) for file in files}
    given = {name: path for name, path in given.items() if path.is_file()}
    request = {"task": "export", "kind": kind, "format": target, "title": title}
    with _file_with(json.dumps(content)) as path:
        given["input"] = path
        with exchange(settings.CONVERTER_JOBS_DIR, request, given, _timeout()) as output:
            made = output / "file"
            if made.is_symlink() or not made.is_file():
                raise ParseFailed("The file could not be made.")
            to.unlink(missing_ok=True)
            with made.open("rb") as source:
                store.write(to, source)
