"""Choose the parser for a file, and turn Office files into PDF first."""

import subprocess
import tempfile
from pathlib import Path

from .blocks import Block, ParsedDocument, ParseError
from .detect import detect
from .markup import parse_epub, parse_html, parse_markdown, parse_text
from .pdf import image_to_pdf, parse_pdf
from .sheets import parse_csv, parse_sheet

OFFICE_TIMEOUT_SECONDS = 300


def parse(path: Path, *, extension: str, output: Path, languages, max_pages) -> ParsedDocument:
    kind = detect(path, extension)
    direct = {
        "sheet": parse_sheet,
        "csv": parse_csv,
        "text": parse_text,
        "markdown": parse_markdown,
        "html": parse_html,
        "epub": parse_epub,
    }
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        if kind in direct:
            document = direct[kind](path)
        elif kind == "legacy_sheet":
            document = parse_sheet(_office(path, "xlsx", work))
        else:
            if kind == "office":
                path = _office(path, "pdf", work)
            elif kind == "image":
                image_to_pdf(path, work / "image.pdf")
                path = work / "image.pdf"
            document = parse_pdf(path, output=output, languages=languages, max_pages=max_pages)
    document.blocks = [clean for block in document.blocks if (clean := _clean(block))]
    if not any(block.type != "heading" for block in document.blocks):
        raise ParseError("No text was found in this file.")
    document.metadata["kind"] = kind
    return document


def _clean(block: Block) -> Block | None:
    # PostgreSQL cannot store the null character, and broken files contain lone surrogates.
    block.text = block.text.replace("\x00", "").encode("utf-8", "replace").decode().rstrip()
    return block if block.text.strip() else None


def _office(path: Path, target: str, work: Path) -> Path:
    """LibreOffice opens the file without running macros or following links."""
    command = [
        "soffice",
        f"-env:UserInstallation=file://{work}/profile",
        "--headless",
        "--norestore",
        "--safe-mode",
        "--convert-to",
        target,
        "--outdir",
        str(work / "converted"),
        str(path),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=OFFICE_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as error:
        raise ParseError("Converting this file took too long.") from error
    except subprocess.CalledProcessError as error:
        raise ParseError("This Office file could not be opened.") from error
    made = list((work / "converted").glob(f"*.{target}"))
    if not made:
        raise ParseError("This file is damaged or protected with a password.")
    return made[0]
