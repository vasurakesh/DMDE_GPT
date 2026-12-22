"""Turns what people make in DMDEGPT into Office files, and Office files into something to edit.

The converter container runs this without any network, because imported files are untrusted.
"""

import json
from pathlib import Path

from ..blocks import ParseError
from ..detect import check_archive_file
from ..libreoffice import convert


def export(content: dict, *, kind: str, target: str, title: str, assets: Path, output: Path):
    """Write `content` to output/file in the format that `target` names."""
    from . import docx_out, pptx_out, text_out, xlsx_out

    made = output / "file"
    writers = {
        "document": ("docx", docx_out),
        "slides": ("pptx", pptx_out),
        "sheet": ("xlsx", xlsx_out),
    }
    if kind == "document" and target in {"md", "txt"}:
        made.write_text(text_out.write(content, target, title), encoding="utf-8")
    elif kind == "sheet" and target == "csv":
        xlsx_out.write_csv(content, made)
    elif kind in writers and target in {writers[kind][0], "pdf"}:
        extension, writer = writers[kind]
        office = output / f"work.{extension}"
        writer.write(content, office, title=title, assets=assets)
        if target == "pdf":
            convert(office, "pdf", output).replace(made)
            office.unlink()
        else:
            office.replace(made)
    else:
        raise ParseError("This cannot be saved in that format.")


def load(path: Path, *, extension: str, output: Path):
    """Read a file into output/content.json, and its pictures into output/assets."""
    from . import docx_in, markdown_in, pptx_in, xlsx_in

    assets = output / "assets"
    assets.mkdir(exist_ok=True)
    readers = {"docx": docx_in, "pptx": pptx_in, "xlsx": xlsx_in}
    legacy = {
        "doc": "docx",
        "odt": "docx",
        "ppt": "pptx",
        "odp": "pptx",
        "xls": "xlsx",
        "ods": "xlsx",
    }
    if extension in {"md", "txt"}:
        content = markdown_in.read(path, is_plain=extension == "txt")
    elif extension in {"csv", "tsv"}:
        content = xlsx_in.read_csv(path)
    elif extension in readers or extension in legacy:
        if extension in legacy:
            extension = legacy[extension]
            path = convert(path, extension, output / "converted")
        check_archive_file(path)
        content = readers[extension].read(path, assets)
    else:
        raise ParseError("This type of file cannot be opened for editing.")
    text = json.dumps(content, ensure_ascii=False)
    (output / "content.json").write_text(text, encoding="utf-8")
