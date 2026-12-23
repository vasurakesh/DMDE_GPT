"""Markdown for the document editor. The models write it, and people bring it."""

import re
from pathlib import Path

import marko
import marko.ext.gfm
from bs4 import BeautifulSoup, NavigableString, Tag

from ..markup import read_text

_MARKS = {
    "strong": "bold",
    "b": "bold",
    "em": "italic",
    "i": "italic",
    "del": "strike",
    "s": "strike",
    "u": "underline",
    "code": "code",
    "sub": "subscript",
    "sup": "superscript",
}
_BLOCKS = {"p", "ul", "ol", "table", "pre", "blockquote", "hr", "h1", "h2", "h3", "h4", "h5", "h6"}


def read(path: Path, *, is_plain: bool = False) -> dict:
    text = read_text(path).replace("\r\n", "\n")
    if is_plain:
        parts = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
        return {"doc": _doc([_plain(part) for part in parts])}
    return {"doc": to_doc(text)}


def _plain(text: str) -> dict:
    content = []
    for index, line in enumerate(text.strip("\n").split("\n")):
        if index:
            content.append({"type": "hardBreak"})
        if line:
            content.append({"type": "text", "text": line})
    return {"type": "paragraph", "content": content}


def to_doc(markdown: str) -> dict:
    html = marko.ext.gfm.gfm.convert(markdown)
    return _doc(_blocks(BeautifulSoup(html, "html.parser")))


def _doc(blocks: list) -> dict:
    return {"type": "doc", "content": blocks or [{"type": "paragraph"}]}


def _blocks(parent: Tag) -> list[dict]:
    blocks, loose = [], []

    def flush():
        if content := _trim(loose):
            blocks.append({"type": "paragraph", "content": content})
        loose.clear()

    for child in parent.children:
        if isinstance(child, Tag) and child.name in _BLOCKS:
            flush()
            blocks += _block(child)
        elif isinstance(child, Tag) and child.name in {"div", "section"}:
            flush()
            blocks += _blocks(child)
        else:
            loose.extend(_inline(child, []))
    flush()
    return blocks


def _block(tag: Tag) -> list[dict]:
    name = tag.name
    if name == "hr":
        return [{"type": "horizontalRule"}]
    if name == "pre":
        code = tag.find("code") or tag
        language = next((c.removeprefix("language-") for c in code.get("class") or []), None)
        text = code.get_text().rstrip("\n")
        content = [{"type": "text", "text": text}] if text else []
        return [{"type": "codeBlock", "attrs": {"language": language}, "content": content}]
    if name == "blockquote":
        return [{"type": "blockquote", "content": _blocks(tag) or [{"type": "paragraph"}]}]
    if name in {"ul", "ol"}:
        items = [
            {"type": "listItem", "content": _item(item)}
            for item in tag.find_all("li", recursive=False)
        ]
        if not items:
            return []
        if name == "ul":
            return [{"type": "bulletList", "content": items}]
        start = str(tag.get("start") or "1")
        attrs = {"start": int(start) if start.isdigit() else 1}
        return [{"type": "orderedList", "attrs": attrs, "content": items}]
    if name == "table":
        return _table(tag)
    content = _trim(_inline_all(tag))
    if name == "p":
        return [{"type": "paragraph", "content": content}] if content else []
    level = min(4, int(name[1]))
    return [{"type": "heading", "attrs": {"level": level}, "content": content}] if content else []


def _item(tag: Tag) -> list[dict]:
    blocks = _blocks(tag)
    if not blocks or blocks[0]["type"] != "paragraph":  # The editor's list items begin with one.
        blocks.insert(0, {"type": "paragraph"})
    return blocks


def _table(tag: Tag) -> list[dict]:
    rows = []
    for row in tag.find_all("tr"):
        cells = []
        for cell in row.find_all(["th", "td"], recursive=False):
            paragraph = {"type": "paragraph", "content": _trim(_inline_all(cell))}
            align = cell.get("align")
            if align in {"center", "right"}:
                paragraph["attrs"] = {"textAlign": align}
            kind = "tableHeader" if cell.name == "th" else "tableCell"
            cells.append({"type": kind, "content": [paragraph]})
        if cells:
            rows.append({"type": "tableRow", "content": cells})
    return [{"type": "table", "content": rows}] if rows else []


def _inline_all(tag: Tag, marks=()) -> list[dict]:
    return [node for child in tag.children for node in _inline(child, list(marks))]


def _inline(child, marks: list[dict]) -> list[dict]:
    if isinstance(child, NavigableString):
        if type(child) is not NavigableString:  # A comment.
            return []
        text = re.sub(r"\s+", " ", str(child))
        return [_text(text, marks)] if text else []
    if child.name == "br":
        return [{"type": "hardBreak"}]
    if child.name == "img":
        return [_text(child["alt"], marks)] if child.get("alt") else []
    if child.name in {"script", "style"}:
        return []
    if child.name == "input":  # A task list.
        return [_text("☑ " if child.has_attr("checked") else "☐ ", marks)]
    if child.name in _MARKS:
        marks = [*marks, {"type": _MARKS[child.name]}]
    elif child.name == "a" and re.match(r"(https?|mailto|tel):", child.get("href", "")):
        marks = [*marks, {"type": "link", "attrs": {"href": child["href"]}}]
    return _inline_all(child, marks)


def _text(text: str, marks: list[dict]) -> dict:
    # The editor's code mark excludes all others.
    if any(mark["type"] == "code" for mark in marks):
        marks = [{"type": "code"}]
    return {"type": "text", "text": text} | ({"marks": marks} if marks else {})


def _trim(nodes: list[dict]) -> list[dict]:
    """Spaces at the edges of a block mean nothing, and the editor allows no empty text."""
    nodes = list(nodes)
    while nodes and nodes[0]["type"] == "text":
        nodes[0] = nodes[0] | {"text": nodes[0]["text"].lstrip()}
        if nodes[0]["text"]:
            break
        nodes.pop(0)
    while nodes and nodes[-1]["type"] == "text":
        nodes[-1] = nodes[-1] | {"text": nodes[-1]["text"].rstrip()}
        if nodes[-1]["text"]:
            break
        nodes.pop()
    return nodes
