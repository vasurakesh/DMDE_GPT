"""Word files for the document editor: words, headings, lists, tables, pictures and changes.

What the editor has no place for, such as text boxes and SmartArt, is left out. DMDEGPT keeps the
original file for that reason.
"""

from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from ..blocks import ParseError
from .common import Pictures, clean
from .docx_out import SIZES

_ALIGN = {"center": "center", "right": "right", "end": "right", "both": "justify"}
_ON = {None, "1", "true", "on"}


def read(path: Path, assets: Path) -> dict:
    try:
        document = Document(str(path))
    except Exception as error:
        raise ParseError("This Word file is damaged or protected with a password.") from error
    return _Reader(document, assets).content()


@dataclass
class _Item:
    """A paragraph that belongs to a list, until the lists are put together."""

    node: dict
    depth: int
    is_ordered: bool


@dataclass
class _Reader:
    document: object
    assets: Path
    suggestions: dict = field(default_factory=dict)
    open_comments: list = field(default_factory=list)

    def content(self) -> dict:
        self.pictures = Pictures(self.assets)
        self.formats = self._number_formats()
        # Word saves the size that a style gives to ordinary text. Only other sizes are kept.
        normal = self.document.styles["Normal"].font.size
        self.normal_size = normal.pt if normal else 11
        blocks = self._blocks(self.document.element.body)
        return {
            "doc": {"type": "doc", "content": blocks or [{"type": "paragraph"}]},
            "page": self._page(),
            "suggestions": self.suggestions,
            "comments": self._comments(),
        }

    def _page(self) -> dict:
        section = self.document.sections[0]
        width, height = section.page_width, section.page_height
        page = {"size": "A4", "landscape": bool(width and height and width > height)}
        if width and height:
            short, long = sorted((width.mm, height.mm))
            for name, (w, h) in SIZES.items():
                if abs(w - short) < 3 and abs(h - long) < 3:
                    page["size"] = name
        if section.left_margin is not None:
            page["margin"] = round(section.left_margin.mm)
        page["header"] = _line(section.header)
        page["footer"] = _line(section.footer)
        xml = section.footer._element.xml + section.header._element.xml
        page["numbers"] = "PAGE" in xml
        return page

    def _comments(self) -> list[dict]:
        found = []
        for comment in self.document.comments:
            at = comment.timestamp
            entry = {
                "author": comment.author,
                "text": clean(comment.text),
                "at": at.isoformat() if at else None,
            }
            found.append({"anchor": f"word-{comment.comment_id}", "entries": [entry]})
        return found

    def _number_formats(self) -> dict[tuple[int, int], bool]:
        """For each list and level of the file, whether it counts or has bullets."""
        try:
            numbering = self.document.part.numbering_part.element
        except (KeyError, NotImplementedError):
            return {}
        abstract = {
            a.get(qn("w:abstractNumId")): {
                int(level.get(qn("w:ilvl"))): level.find(qn("w:numFmt")).get(qn("w:val"))
                for level in a.findall(qn("w:lvl"))
                if level.find(qn("w:numFmt")) is not None
            }
            for a in numbering.findall(qn("w:abstractNum"))
        }
        formats = {}
        for num in numbering.findall(qn("w:num")):
            levels = abstract.get(num.find(qn("w:abstractNumId")).get(qn("w:val")), {})
            for level, kind in levels.items():
                formats[int(num.get(qn("w:numId"))), level] = kind not in {"bullet", "none"}
        return formats

    # --- blocks

    def _blocks(self, parent) -> list[dict]:
        found: list = []
        for child in parent.iterchildren():
            if child.tag == qn("w:p"):
                found += self._paragraph(child)
            elif child.tag == qn("w:tbl"):
                found.append(self._table(child))
            elif child.tag == qn("w:sdt") and child.find(qn("w:sdtContent")) is not None:
                found += self._blocks(child.find(qn("w:sdtContent")))
        return _nest(found)

    def _paragraph(self, element) -> list:
        paragraph = Paragraph(element, self.document)
        style = (paragraph.style.name or "") if paragraph.style is not None else ""
        inline, after = self._inline(element, [])
        attrs = {}
        properties = element.pPr
        if properties is not None and properties.jc is not None:
            align = _ALIGN.get(properties.jc.get(qn("w:val")))
            if align:
                attrs["textAlign"] = align
        node = {"type": "paragraph", "content": inline}
        level = _heading_level(style)
        if level and inline:
            node = {"type": "heading", "content": inline}
            attrs["level"] = level
        if attrs:
            node["attrs"] = attrs
        found: list = []
        listed = None if level else self._list_place(paragraph, style)
        if listed and inline:
            found.append(_Item(node, *listed))
        elif style in {"Quote", "Intense Quote"} and inline:
            found.append({"type": "blockquote", "content": [node]})
        elif inline or not after:
            found.append(node)
        return found + after

    def _list_place(self, paragraph, style: str) -> tuple[int, bool] | None:
        for properties in (paragraph._p.pPr, _style_properties(paragraph)):
            numbers = properties.numPr if properties is not None else None
            if numbers is not None and numbers.numId is not None:
                if numbers.numId.val == 0:
                    return None
                depth = numbers.ilvl.val if numbers.ilvl is not None else 0
                if style[-1:].isdigit() and style.startswith("List "):
                    depth = max(depth, int(style[-1]) - 1)
                key = (numbers.numId.val, numbers.ilvl.val if numbers.ilvl is not None else 0)
                return min(depth, 8), self.formats.get(key, False)
        return None

    def _table(self, element) -> dict:
        rows, open_cells = [], {}
        for row_index, row in enumerate(element.findall(qn("w:tr"))):
            cells, column = [], 0
            properties = row.find(qn("w:trPr"))
            is_header = properties is not None and properties.find(qn("w:tblHeader")) is not None
            for cell in row.findall(qn("w:tc")):
                about = cell.find(qn("w:tcPr"))
                span = about.find(qn("w:gridSpan")) if about is not None else None
                across = int(span.get(qn("w:val"))) if span is not None else 1
                merged = about.find(qn("w:vMerge")) if about is not None else None
                if merged is not None and merged.get(qn("w:val")) != "restart":
                    above = open_cells.get(column)
                    if above is not None:
                        above["attrs"]["rowspan"] += 1
                    column += across
                    continue
                attrs = {"colspan": across, "rowspan": 1}
                shade = about.find(qn("w:shd")) if about is not None else None
                fill = shade.get(qn("w:fill")) if shade is not None else None
                if fill and fill not in {"auto", "FFFFFF"} and not (is_header and fill == "E5E7EB"):
                    attrs["backgroundColor"] = f"#{fill.lower()}"
                node = {
                    "type": "tableHeader" if is_header else "tableCell",
                    "attrs": attrs,
                    "content": self._blocks(cell) or [{"type": "paragraph"}],
                }
                open_cells[column] = node if merged is not None else None
                cells.append(node)
                column += across
            # A row that only continues cells from above has no cells of its own.
            if cells:
                rows.append({"type": "tableRow", "content": cells})
            elif row_index:
                for above in open_cells.values():
                    if above is not None:
                        above["attrs"]["rowspan"] = max(1, above["attrs"]["rowspan"] - 1)
        return {"type": "table", "content": rows}

    # --- words

    def _inline(self, parent, marks: list[dict]) -> tuple[list, list]:
        """The words of a paragraph, and the pictures and page breaks that come after it."""
        inline, after = [], []
        for child in parent.iterchildren():
            tag = child.tag
            if tag == qn("w:r"):
                self._run(child, marks, inline, after)
            elif tag in {qn("w:ins"), qn("w:moveTo"), qn("w:del"), qn("w:moveFrom")}:
                kind = "insertion" if tag in {qn("w:ins"), qn("w:moveTo")} else "deletion"
                key = f"word-{len(self.suggestions) + 1}"
                self.suggestions[key] = {
                    "author": child.get(qn("w:author")) or "",
                    "at": child.get(qn("w:date")),
                }
                more = self._inline(child, [*marks, {"type": kind, "attrs": {"id": key}}])
                inline += more[0]
                after += more[1]
            elif tag == qn("w:hyperlink"):
                own = marks
                relation = self.document.part.rels.get(child.get(qn("r:id")) or "")
                if relation is not None and relation.is_external:
                    href = relation.target_ref
                    if href.lower().startswith(("http://", "https://", "mailto:", "tel:")):
                        own = [*marks, {"type": "link", "attrs": {"href": href}}]
                more = self._inline(child, own)
                inline += more[0]
                after += more[1]
            elif tag == qn("w:commentRangeStart"):
                self.open_comments.append(child.get(qn("w:id")))
            elif tag == qn("w:commentRangeEnd"):
                if child.get(qn("w:id")) in self.open_comments:
                    self.open_comments.remove(child.get(qn("w:id")))
            elif tag in {qn("w:smartTag"), qn("w:fldSimple"), qn("w:sdt")}:
                inner = child.find(qn("w:sdtContent")) if tag == qn("w:sdt") else child
                if inner is not None:
                    more = self._inline(inner, marks)
                    inline += more[0]
                    after += more[1]
        return _joined(inline), after

    def _run(self, element, marks, inline, after):
        own = [*self._format(Run(element, None)), *marks]
        own += [{"type": "comment", "attrs": {"id": f"word-{c}"}} for c in self.open_comments]
        for child in element.iterchildren():
            if child.tag in {qn("w:t"), qn("w:delText")}:
                if text := clean(child.text):
                    inline.append({"type": "text", "text": text, "marks": own})
            elif child.tag == qn("w:tab"):
                inline.append({"type": "text", "text": "\t", "marks": own})
            elif child.tag == qn("w:noBreakHyphen"):
                inline.append({"type": "text", "text": "\u2011", "marks": own})
            elif child.tag in {qn("w:br"), qn("w:cr")}:
                if child.get(qn("w:type")) == "page":
                    after.append({"type": "pageBreak"})
                else:
                    inline.append({"type": "hardBreak"})
            elif child.tag == qn("w:drawing"):
                after += self._pictures(child)

    def _pictures(self, drawing) -> list[dict]:
        found = []
        about = drawing.find(".//" + qn("wp:docPr"))
        size = drawing.find(".//" + qn("wp:extent"))
        for blip in drawing.iter(qn("a:blip")):
            relation = self.document.part.rels.get(blip.get(qn("r:embed")) or "")
            if relation is None or relation.is_external:
                continue
            if name := self.pictures.add(relation.target_part.blob):
                attrs = {
                    "asset": name,
                    "alt": (about.get("descr") or "") if about is not None else "",
                }
                if size is not None:
                    attrs["width"] = round(int(size.get("cx")) / 9525)
                found.append({"type": "image", "attrs": attrs})
        return found

    def _format(self, run: Run) -> list[dict]:
        properties = run._r.rPr
        if properties is None:
            return []
        marks = []
        for tag, name in (("b", "bold"), ("i", "italic"), ("strike", "strike")):
            element = properties.find(qn(f"w:{tag}"))
            if element is not None and element.get(qn("w:val")) in _ON:
                marks.append({"type": name})
        underline = properties.find(qn("w:u"))
        if underline is not None and underline.get(qn("w:val")) not in {None, "none"}:
            marks.append({"type": "underline"})
        raised = properties.find(qn("w:vertAlign"))
        if raised is not None and raised.get(qn("w:val")) in {"subscript", "superscript"}:
            marks.append({"type": raised.get(qn("w:val"))})
        style = {}
        color = properties.find(qn("w:color"))
        value = color.get(qn("w:val")) if color is not None else None
        if value and value.lower() not in {"auto", "000000"} and len(value) == 6:
            style["color"] = f"#{value.lower()}"
        size = properties.find(qn("w:sz"))
        if size is not None and (points := int(size.get(qn("w:val"))) / 2) != self.normal_size:
            style["fontSize"] = f"{points:g}pt"
        if style:
            marks.append({"type": "textStyle", "attrs": style})
        shade, bright = properties.find(qn("w:shd")), properties.find(qn("w:highlight"))
        fill = shade.get(qn("w:fill")) if shade is not None else None
        if fill and fill.lower() != "auto":
            marks.append({"type": "highlight", "attrs": {"color": f"#{fill.lower()}"}})
        elif bright is not None and bright.get(qn("w:val")) != "none":
            marks.append({"type": "highlight", "attrs": {"color": "#fef08a"}})
        return marks


def _line(part) -> str:
    text = " ".join(p.text.replace("\t", " ").strip() for p in part.paragraphs if p.text.strip())
    return clean(text).strip()


def _heading_level(style: str) -> int:
    if style == "Title":
        return 1
    if style.startswith("Heading ") and style[8:].isdigit():
        return min(4, int(style[8:]))
    return 0


def _style_properties(paragraph):
    style = paragraph.style
    while style is not None:
        properties = style.element.pPr
        if properties is not None and properties.numPr is not None:
            return properties
        style = style.base_style
    return None


def _joined(nodes: list[dict]) -> list[dict]:
    """Word splits text into many runs. Neighbours that look the same become one."""
    joined: list[dict] = []
    for node in nodes:
        if node["type"] == "text" and not node.get("marks"):
            node = {"type": "text", "text": node["text"]}
        last = joined[-1] if joined else None
        if (
            last
            and node["type"] == last["type"] == "text"
            and node.get("marks") == last.get("marks")
        ):
            last["text"] += node["text"]
        else:
            joined.append(dict(node))
    return joined


def _nest(found: list) -> list[dict]:
    """Put paragraphs of a list into the nested lists that the editor uses."""
    blocks: list[dict] = []
    stack: list[dict] = []  # The open list of each depth.
    for entry in found:
        if not isinstance(entry, _Item):
            stack = []
            blocks.append(entry)
            continue
        kind = "orderedList" if entry.is_ordered else "bulletList"
        depth = min(entry.depth, len(stack))
        del stack[depth + 1 :]
        if len(stack) == depth + 1 and stack[depth]["type"] != kind:
            del stack[depth:]
        if len(stack) == depth:
            made = {"type": kind, "content": []}
            if depth:
                stack[depth - 1]["content"][-1]["content"].append(made)
            else:
                blocks.append(made)
            stack.append(made)
        stack[depth]["content"].append({"type": "listItem", "content": [entry.node]})
    return blocks
