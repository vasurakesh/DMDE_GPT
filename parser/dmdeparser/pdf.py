"""PDF files, and everything that is turned into a PDF first."""

import os
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

from .blocks import Block, Page, ParsedDocument, ParseError, table_markdown

PAGE_IMAGE_WIDTH = 1240
_LEVELS = {"title": 1, "section_header": 2}


@lru_cache(maxsize=1)
def _converter(languages: tuple[str, ...]):
    # Importing Docling takes seconds, so formats that do not need it do not wait for it.
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(
        artifacts_path=os.environ["DOCLING_ARTIFACTS_PATH"],
        do_ocr=True,
        do_table_structure=True,
        # Never fetch anything or run code that came with a model.
        enable_remote_services=False,
        allow_external_plugins=False,
        ocr_options=TesseractCliOcrOptions(lang=list(languages)),
        accelerator_options=AcceleratorOptions(
            num_threads=int(os.environ.get("PARSER_THREADS", "4")), device=AcceleratorDevice.CPU
        ),
    )
    return DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
    )


def parse_pdf(path: Path, *, output: Path, languages: list[str], max_pages: int) -> ParsedDocument:
    pages, metadata = _render(path, output / "pages", max_pages)
    result = _converter(tuple(languages)).convert(path, raises_on_error=False)
    if result.status.name not in {"SUCCESS", "PARTIAL_SUCCESS"}:
        raise ParseError("The text of this file could not be read.")
    blocks = _blocks(result.document)
    rank_headings(blocks)
    return ParsedDocument(blocks, pages, metadata)


def rank_headings(blocks: list[Block]):
    """A PDF does not say which heading is above another, so larger letters count as higher."""
    headings = [b for b in blocks if b.type == "heading" and b.boxes]
    heights = {id(b): min(bottom - top for _, top, _, bottom in b.boxes) for b in headings}
    levels: list[float] = []  # The tallest heading of each level.
    for height in sorted(heights.values(), reverse=True):
        if not levels or height < levels[-1] * 0.85:
            levels.append(height)
    for block in headings:
        block.level = min(4, sum(heights[id(block)] <= height for height in levels))


def image_to_pdf(path: Path, target: Path):
    try:
        with Image.open(path) as image:
            frames = []
            for index in range(getattr(image, "n_frames", 1)):
                image.seek(index)
                frames.append(image.convert("RGB"))
            dpi = image.info.get("dpi", (0, 0))[0]
    except Exception as error:
        raise ParseError("This image is damaged or too large.") from error
    # A photo often claims 72 dots per inch, which would make an enormous page.
    dpi = float(dpi) if dpi and dpi >= 100 else max(100.0, frames[0].width / 8.27)
    frames[0].save(target, "PDF", resolution=dpi, save_all=True, append_images=frames[1:])


def _render(path: Path, folder: Path, max_pages: int) -> tuple[list[Page], dict[str, str]]:
    """Save a picture of each page. People see these, and never the PDF's own code."""
    try:
        document = pdfium.PdfDocument(path)
    except pdfium.PdfiumError as error:
        text = "This PDF is damaged."
        if "password" in str(error).lower():
            text = "This PDF is protected with a password. Remove the password and upload it again."
        raise ParseError(text) from error
    try:
        if len(document) > max_pages:
            raise ParseError(f"This document has more than {max_pages:,} pages. Split it first.")
        if len(document) == 0:
            raise ParseError("This PDF has no pages.")
        folder.mkdir(parents=True, exist_ok=True)
        pages = []
        for number, page in enumerate(document, 1):
            width, height = page.get_size()
            scale = min(PAGE_IMAGE_WIDTH / width, 3 * PAGE_IMAGE_WIDTH / height)
            image = page.render(scale=scale).to_pil().convert("RGB")
            image.save(folder / f"{number}.webp", quality=75, method=2)
            pages.append(Page(number, width, height))
            page.close()
        raw = document.get_metadata_dict(skip_empty=True)
        metadata = {k.lower(): v[:300] for k, v in raw.items() if k in {"Title", "Author"}}
        return pages, metadata
    finally:
        document.close()


def _blocks(document) -> list[Block]:
    from docling_core.types.doc import (
        ContentLayer,
        DocItemLabel,
        SectionHeaderItem,
        TableItem,
        TextItem,
    )

    running = {DocItemLabel.PAGE_HEADER, DocItemLabel.PAGE_FOOTER}
    layers = set(ContentLayer)
    items = [item for item, _ in document.iterate_items(included_content_layers=layers)]
    repeated = Counter(item.text for item in items if getattr(item, "label", None) in running)
    blocks = []
    for item in items:
        if getattr(item, "label", None) in running:
            if repeated[item.text] > 1 or not re.search(r"[^\W\d]{4}", item.text):
                continue
            # A line that appears once is no running header. On page 1 it is often the title.
            first = item.label == DocItemLabel.PAGE_HEADER and not blocks
            blocks += _place(document, item, "heading" if first else "text", int(first), item.text)
            continue
        if isinstance(item, TableItem):
            kind, level = "table", 0
            rows = [[cell.text for cell in row] for row in item.data.grid]
            text = table_markdown(rows) if rows else ""
        elif isinstance(item, TextItem):
            text, level = item.text, _LEVELS.get(item.label.value, 0)
            if isinstance(item, SectionHeaderItem):
                level = item.level + 1
            kind = (
                "heading"
                if level
                else {
                    "list_item": "list",
                    "code": "code",
                    "caption": "caption",
                }.get(item.label.value, "text")
            )
            if kind == "list":
                marker = getattr(item, "marker", "") or "-"
                text = f"{marker} {text}"
        else:
            continue
        if not text.strip():
            continue
        blocks += _place(document, item, kind, level, text)
    return blocks


def _place(document, item, kind, level, text) -> list[Block]:
    """A paragraph that runs over to the next page becomes one block a page."""
    if not item.prov:
        return [Block(kind, text, level)]
    by_page: dict[int, tuple[list, list]] = {}
    for prov in item.prov:
        size = document.pages[prov.page_no].size
        box = prov.bbox.to_top_left_origin(size.height)
        spans, boxes = by_page.setdefault(prov.page_no, ([], []))
        spans.append(prov.charspan)
        edges = (box.l / size.width, box.t / size.height, box.r / size.width, box.b / size.height)
        boxes.append([round(min(1, max(0, e)), 4) for e in edges])
    if len(by_page) == 1 or kind != "text":
        page, (_, boxes) = next(iter(by_page.items()))
        return [Block(kind, text, level, page, boxes)]
    parts = [
        Block(
            kind,
            text[min(s[0] for s in spans) : max(s[1] for s in spans)].strip(),
            level,
            page,
            boxes,
        )
        for page, (spans, boxes) in by_page.items()
    ]
    return [part for part in parts if part.text]
