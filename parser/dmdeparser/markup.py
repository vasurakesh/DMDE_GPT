"""Text, Markdown, HTML and EPUB."""

import re
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import marko
import marko.ext.gfm
from bs4 import BeautifulSoup, NavigableString, Tag

from .blocks import Block, ParsedDocument, ParseError, table_markdown

_SKIP = {"script", "style", "noscript", "template", "svg", "nav", "iframe", "head"}
_TEXT_TAGS = {"p", "blockquote", "dt", "dd", "figcaption", "address"}
_CONTAINERS = {"div", "section", "article", "main", "body", "header", "footer", "aside", "figure"}


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for encoding in (
        ("utf-8-sig", "utf-16")
        if data[:2] in {b"\xff\xfe", b"\xfe\xff"}
        else (
            "utf-8-sig",
            "cp1252",
        )
    ):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_text(path: Path) -> ParsedDocument:
    text = read_text(path).replace("\r\n", "\n").replace("\f", "\n\n")
    parts = [part.strip("\n") for part in re.split(r"\n\s*\n", text)]
    return ParsedDocument([Block("text", part) for part in parts if part.strip()])


def parse_markdown(path: Path) -> ParsedDocument:
    text = re.sub(r"\A---\n.*?\n---\n", "", read_text(path).replace("\r\n", "\n"), flags=re.DOTALL)
    return ParsedDocument(html_blocks(marko.ext.gfm.gfm.convert(text)))


def parse_html(path: Path) -> ParsedDocument:
    html = read_text(path)
    title = BeautifulSoup(html, "html.parser").title
    metadata = {"title": _words(title)} if title and _words(title) else {}
    return ParsedDocument(html_blocks(html), metadata=metadata)


def parse_epub(path: Path) -> ParsedDocument:
    try:
        with zipfile.ZipFile(path) as archive:
            container = BeautifulSoup(archive.read("META-INF/container.xml"), "html.parser")
            package_path = container.find("rootfile")["full-path"]
            package = BeautifulSoup(archive.read(package_path), "html.parser")
            folder = PurePosixPath(package_path).parent
            files = {item["id"]: item["href"] for item in package.find_all("item")}
            blocks: list[Block] = []
            for reference in package.find_all("itemref"):
                name = str(folder / unquote(files[reference["idref"]]))
                blocks += html_blocks(archive.read(name).decode("utf-8", errors="replace"))
            metadata = {}
            for key, tag in (("title", "dc:title"), ("author", "dc:creator")):
                found = package.find(tag)
                if found and _words(found):
                    metadata[key] = _words(found)
    except (KeyError, TypeError, zipfile.BadZipFile) as error:
        raise ParseError("This e-book is damaged.") from error
    return ParsedDocument(blocks, metadata=metadata)


def html_blocks(html: str) -> list[Block]:
    soup = BeautifulSoup(html, "html.parser")
    blocks: list[Block] = []
    _walk(soup.body or soup, blocks)
    return blocks


def _walk(parent: Tag, blocks: list[Block]):
    loose: list[str] = []

    def flush():
        text = " ".join(" ".join(loose).split())
        loose.clear()
        if text:
            blocks.append(Block("text", text))

    for child in parent.children:
        if isinstance(child, NavigableString):
            if type(child) is NavigableString:  # Not a comment or a document type.
                loose.append(str(child))
            continue
        name = child.name
        if name in _SKIP:
            continue
        if re.fullmatch(r"h[1-6]", name):
            flush()
            if text := _words(child):
                blocks.append(Block("heading", text, level=int(name[1])))
        elif name in {"ul", "ol"}:
            flush()
            _list(child, blocks, depth=0)
        elif name == "table":
            flush()
            rows = [
                [_words(cell) for cell in row.find_all(["th", "td"], recursive=False)]
                for row in child.find_all("tr")
            ]
            if rows := [row for row in rows if any(row)]:
                blocks.append(Block("table", table_markdown(rows)))
        elif name == "pre":
            flush()
            if child.get_text().strip():
                blocks.append(Block("code", child.get_text().strip("\n")))
        elif name in _TEXT_TAGS and not child.find(["p", "ul", "ol", "table", "pre"]):
            flush()
            if text := _words(child):
                blocks.append(Block("text", text))
        elif name in _CONTAINERS or child.find(["p", "div", "h1", "h2", "h3", "table", "ul", "ol"]):
            flush()
            _walk(child, blocks)
        elif name == "br":
            loose.append(" ")
        else:
            loose.append(child.get_text())
    flush()


def _list(tag: Tag, blocks: list[Block], depth: int):
    for number, item in enumerate(tag.find_all("li", recursive=False), 1):
        nested = [n.extract() for n in item.find_all(["ul", "ol"]) if n.find_parent("li") is item]
        mark = f"{number}." if tag.name == "ol" else "-"
        if text := _words(item):
            blocks.append(Block("list", "  " * depth + f"{mark} {text}"))
        for inner in nested:
            _list(inner, blocks, depth + 1)


def _words(tag: Tag) -> str:
    return " ".join(tag.get_text(" ").split())
