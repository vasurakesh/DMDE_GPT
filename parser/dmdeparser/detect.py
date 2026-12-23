"""Decide what a file is from its content. The file name only settles which kind of text it is."""

import zipfile
from pathlib import Path

from .blocks import ParseError

MAX_UNPACKED_BYTES = 2_000_000_000
MAX_RATIO = 200

_MAGIC = [
    (b"%PDF-", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "image"),
    (b"\xff\xd8\xff", "image"),
    (b"II*\x00", "image"),
    (b"MM\x00*", "image"),
]
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_OLE_KINDS = {"doc": "office", "ppt": "office", "xls": "legacy_sheet"}
_TEXT_KINDS = {
    "csv": "csv",
    "tsv": "csv",
    "md": "markdown",
    "markdown": "markdown",
    "html": "html",
    "htm": "html",
    "xhtml": "html",
    "txt": "text",
    "log": "text",
}


def detect(path: Path, extension: str) -> str:
    """One of pdf, image, office, sheet, legacy_sheet, epub, csv, markdown, html or text."""
    with path.open("rb") as file:
        head = file.read(8192)
    if not head:
        raise ParseError("This file is empty.")
    # Some programs write a few bytes before the PDF header.
    if b"%PDF-" in head[:1024]:
        return "pdf"
    for magic, kind in _MAGIC:
        if head.startswith(magic):
            return kind
    if head.startswith(b"PK\x03\x04"):
        return _zip_kind(path)
    if head.startswith(_OLE):
        if extension in _OLE_KINDS:
            return _OLE_KINDS[extension]
        # Office stores a password-protected DOCX, XLSX or PPTX in this older container.
        raise ParseError("This file is protected with a password, or its type is not supported.")
    if extension in _TEXT_KINDS and b"\x00" not in head.replace(b"\xff\xfe", b"", 1)[:1]:
        return _TEXT_KINDS[extension]
    raise ParseError("This type of file is not supported.")


def _zip_kind(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            check_archive(archive)
            names = set(archive.namelist())
            if "mimetype" in names:
                mimetype = archive.read("mimetype").strip()
                if mimetype == b"application/epub+zip":
                    return "epub"
                if mimetype == b"application/vnd.oasis.opendocument.spreadsheet":
                    return "legacy_sheet"
                if mimetype.startswith(b"application/vnd.oasis.opendocument."):
                    return "office"
    except (zipfile.BadZipFile, KeyError, RuntimeError) as error:
        raise ParseError("This file is damaged.") from error
    if "xl/workbook.xml" in names:
        return "sheet"
    if any(name.startswith(("word/", "ppt/")) for name in names):
        return "office"
    raise ParseError("This type of file is not supported.")


def check_archive(archive: zipfile.ZipFile):
    """Refuse files that would unpack to an enormous size."""
    items = archive.infolist()
    unpacked = sum(item.file_size for item in items)
    packed = sum(item.compress_size for item in items) or 1
    if unpacked > MAX_UNPACKED_BYTES or (unpacked > 50_000_000 and unpacked / packed > MAX_RATIO):
        raise ParseError("This file unpacks to an unreasonable size, so it was refused.")


def check_archive_file(path: Path):
    try:
        with zipfile.ZipFile(path) as archive:
            check_archive(archive)
    except zipfile.BadZipFile as error:
        # Office stores a password-protected file in an older container, which is no archive.
        raise ParseError("This file is damaged or protected with a password.") from error
