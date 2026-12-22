"""The normalized form of a document, whatever its original format.

A block is a heading, a paragraph, a list item, a table or a piece of code. Blocks of a paged
document say on which page they are and where, as fractions of the page from its top left corner.
"""

from dataclasses import asdict, dataclass, field


class ParseError(Exception):
    """The file cannot be read. The message is shown to the person who uploaded it."""


@dataclass
class Block:
    type: str  # heading, text, list, table, code or caption
    text: str
    level: int = 0  # 1 for a main heading, 2 for the next, and so on
    page: int | None = None
    boxes: list[list[float]] = field(default_factory=list)  # left, top, right, bottom


@dataclass
class Page:
    number: int
    width: float
    height: float


@dataclass
class ParsedDocument:
    blocks: list[Block]
    pages: list[Page] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def table_markdown(rows: list[list[str]]) -> str:
    """The first row is the heading. Markdown keeps rows readable for people and models."""
    clean = [[" ".join(str(c).split()).replace("|", "\\|") for c in row] for row in rows]
    width = max(len(row) for row in clean)
    lines = ["| " + " | ".join(row + [""] * (width - len(row))) + " |" for row in clean]
    lines.insert(1, "|" + " --- |" * width)
    return "\n".join(lines)
