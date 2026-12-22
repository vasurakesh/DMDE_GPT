"""Split a parsed document into sections, and sections into the parts that are searched."""

import re
from dataclasses import dataclass, field

from core.tokens import estimate_tokens

JOINER = "\n\n"
_SENTENCE_END = re.compile(r"(?<=[.!?。\uff01\uff1f।])\s+|\n+")


@dataclass
class Part:
    text: str
    page: int | None
    boxes: list
    start: int
    end: int


@dataclass
class Section:
    text: str
    heading_path: list[str]
    page: int | None
    parts: list[Part] = field(default_factory=list)


@dataclass
class _Unit:
    text: str
    page: int | None
    boxes: list
    tokens: int


def split(blocks: list[dict], *, part_tokens: int, section_tokens: int) -> list[Section]:
    """A heading always starts a section, so that a passage never mixes two subjects."""
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    waiting: list[_Unit] = []

    def flush():
        if waiting:
            sections.append(_section(waiting, [text for _, text in path], part_tokens))
            waiting.clear()

    for block in blocks:
        if block["type"] == "heading":
            flush()
            level = block["level"] or 1
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, " ".join(block["text"].split())[:300]))
            continue
        for unit in _units(block, part_tokens):
            if waiting and sum(u.tokens for u in waiting) + unit.tokens > section_tokens:
                flush()
            waiting.append(unit)
    flush()
    return sections


def _section(units: list[_Unit], path: list[str], part_tokens: int) -> Section:
    section = Section(JOINER.join(u.text for u in units), path, units[0].page)
    at, tokens = 0, 0
    for unit in units:
        end = at + len(unit.text)
        last = section.parts[-1] if section.parts else None
        # A part stays on one page, so that its citation can open that page.
        if last and last.page == unit.page and tokens + unit.tokens <= part_tokens:
            last.end = end
            last.boxes = last.boxes + [box for box in unit.boxes if box not in last.boxes]
            tokens += unit.tokens
        else:
            section.parts.append(Part("", unit.page, list(unit.boxes), at, end))
            tokens = unit.tokens
        at = end + len(JOINER)
    for part in section.parts:
        part.text = section.text[part.start : part.end]
    return section


def _units(block: dict, limit: int):
    """The block itself, or pieces of it if it is longer than a part may be."""
    text = block["text"]
    if estimate_tokens(text) <= limit:
        pieces = [text]
    elif block["type"] == "table":
        pieces = _split_table(text, limit)
    else:
        pieces = _pack(_SENTENCE_END.split(text), limit, " ")
    for piece in pieces:
        yield _Unit(piece, block["page"], block["boxes"], estimate_tokens(piece))


def _split_table(text: str, limit: int) -> list[str]:
    lines = text.split("\n")
    heading, rows = "\n".join(lines[:2]), lines[2:]
    left = max(50, limit - estimate_tokens(heading))
    return [f"{heading}\n{rows}" for rows in _pack(rows, left, "\n")]


def _pack(pieces: list[str], limit: int, joiner: str) -> list[str]:
    packed: list[str] = []
    for piece in pieces:
        for small in _cut(piece, limit):
            if packed and estimate_tokens(packed[-1] + joiner + small) <= limit:
                packed[-1] += joiner + small
            else:
                packed.append(small)
    return packed


def _cut(text: str, limit: int) -> list[str]:
    """A single endless sentence is cut at a space, or anywhere if it has none."""
    parts = []
    while estimate_tokens(text) > limit:
        length = max(1, int(len(text) * limit / estimate_tokens(text) * 0.95))
        space = text.rfind(" ", length // 2, length)
        length = space if space > 0 else length
        parts.append(text[:length])
        text = text[length:].lstrip()
    return [*parts, text] if text else parts
