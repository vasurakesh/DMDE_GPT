"""Word files from the document editor."""

import re
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Emu, Mm, Pt, RGBColor
from docx.text.run import Run

from .common import asset, clean, number, rgb

SIZES = {"A4": (210, 297), "Letter": (215.9, 279.4), "A3": (297, 420), "Legal": (215.9, 355.6)}
_ALIGN = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
}
_PIXEL = 9525  # EMU
_CHANGES = {"insertion", "deletion"}


def write(content: dict, path: Path, *, title: str, assets: Path):
    _Writer(content, title, assets).document.save(path)


class _Writer:
    def __init__(self, content: dict, title: str, assets: Path):
        self.assets = assets
        self.suggestions = content.get("suggestions") or {}
        self.comments = {c["anchor"]: c for c in content.get("comments") or []}
        self.commented: dict[str, list] = {}
        self.changes = 0
        self.document = Document()
        self.document.core_properties.title = clean(title)
        self.document.core_properties.author = clean(content.get("author"))
        self._styles()
        self._page(content.get("page") or {})
        self._blocks(content["doc"].get("content") or [], self.document)
        self._write_comments()

    def _styles(self):
        normal = self.document.styles["Normal"]
        normal.font.name, normal.font.size = "Calibri", Pt(11)
        normal.paragraph_format.space_after = Pt(8)
        normal.paragraph_format.line_spacing = 1.15
        for level, size in enumerate((20, 16, 13, 12), 1):
            style = self.document.styles[f"Heading {level}"]
            style.font.size, style.font.name = Pt(size), "Calibri"
            style.font.color.rgb = RGBColor(0x11, 0x18, 0x27)
            fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
            for name in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
                fonts.attrib.pop(qn(f"w:{name}"), None)

    def _page(self, page: dict):
        section = self.document.sections[0]
        width, height = SIZES.get(page.get("size"), SIZES["A4"])
        if page.get("landscape"):
            width, height = height, width
            section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = Mm(width), Mm(height)
        margin = Mm(min(60, max(5, number(page.get("margin"), 25))))
        section.left_margin = section.right_margin = margin
        section.top_margin = section.bottom_margin = margin
        self.text_width = section.page_width - 2 * margin
        if header := clean(page.get("header")):
            section.header.paragraphs[0].text = header
        footer = section.footer.paragraphs[0]
        footer.text = clean(page.get("footer"))
        if page.get("numbers"):
            if footer.text:
                footer.add_run("\t\t")
            else:
                footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _field(footer, "PAGE")

    # --- blocks

    def _blocks(self, nodes: list, parent, *, style: str | None = None, change=None):
        for node in nodes:
            kind = node.get("type")
            inherited = _change(node) or change
            if kind in {"paragraph", "heading"}:
                name = f"Heading {self._level(node)}" if kind == "heading" else style
                self._paragraph(parent, node, name, inherited)
            elif kind in {"bulletList", "orderedList"}:
                self._list(node, parent, 0, inherited)
            elif kind == "blockquote":
                self._blocks(node.get("content") or [], parent, style="Quote", change=inherited)
            elif kind == "codeBlock":
                self._code(node, parent, inherited)
            elif kind == "table":
                self._table(node, parent, inherited)
            elif kind == "image":
                self._image(node, parent)
            elif kind == "horizontalRule":
                _bottom_line(parent.add_paragraph())
            elif kind == "pageBreak":
                parent.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def _level(self, node) -> int:
        return int(min(4, max(1, number((node.get("attrs") or {}).get("level"), 1))))

    def _paragraph(self, parent, node, style, change):
        paragraph = parent.add_paragraph(style=style)
        align = (node.get("attrs") or {}).get("textAlign")
        if align in _ALIGN:
            paragraph.alignment = _ALIGN[align]
        self._inline(paragraph, node.get("content") or [], change)
        if change:
            # The paragraph mark was added or removed too, and not only the words.
            properties = paragraph._p.get_or_add_pPr()
            marks = OxmlElement("w:rPr")
            marks.append(self._change_element(change))
            properties.append(marks)
        return paragraph

    def _list(self, node, parent, depth, change):
        base = "List Number" if node["type"] == "orderedList" else "List Bullet"
        style = base if depth == 0 else f"{base} {min(3, depth + 1)}"
        number_id = None
        if node["type"] == "orderedList":
            start = int(number((node.get("attrs") or {}).get("start"), 1))
            number_id = self._new_numbering(style, start)
        for item in node.get("content") or []:
            inherited = _change(item) or change
            is_first = True
            for child in item.get("content") or []:
                if child.get("type") in {"bulletList", "orderedList"}:
                    self._list(child, parent, depth + 1, inherited)
                elif child.get("type") == "paragraph" and is_first:
                    own = _change(child) or inherited
                    made = self._paragraph(parent, child, style, own)
                    if number_id is not None:
                        _set_numbering(made, number_id)
                    is_first = False
                elif child.get("type") == "paragraph":
                    self._paragraph(parent, child, "List Continue", _change(child) or inherited)
                else:
                    self._blocks([child], parent, change=inherited)

    def _new_numbering(self, style: str, start: int) -> int:
        """Word would otherwise go on counting from the list before this one."""
        numbering = self.document.part.numbering_part.element
        used = self.document.styles[style].element.pPr.numPr.numId.val
        abstract = numbering.num_having_numId(used).abstractNumId.val
        made = numbering.add_num(abstract)
        made.add_lvlOverride(ilvl=0).add_startOverride(start)
        return made.numId

    def _code(self, node, parent, change):
        lines = "".join(t.get("text", "") for t in node.get("content") or []).split("\n")
        paragraph = parent.add_paragraph()
        paragraph.paragraph_format.line_spacing = 1.0
        _shade(paragraph._p.get_or_add_pPr(), "F3F4F6")
        for index, line in enumerate(lines):
            run = self._run(paragraph, line, change)
            run.font.name, run.font.size = "Consolas", Pt(9.5)
            if index < len(lines) - 1:
                run.add_break()

    def _table(self, node, parent, change):
        rows = node.get("content") or []
        spans, width = _grid(rows)
        if not rows or not width:
            return
        table = parent.add_table(len(rows), width)
        table.style = self.document.styles["Table Grid"]
        for (row, column), (cell, height, across) in spans.items():
            target = table.cell(row, column)
            if height > 1 or across > 1:
                target = target.merge(table.cell(row + height - 1, column + across - 1))
            self._blocks(cell.get("content") or [], target, change=_change(cell) or change)
            _drop_first_paragraph(target)
            for paragraph in target.paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
            fill = rgb((cell.get("attrs") or {}).get("backgroundColor"))
            if cell.get("type") == "tableHeader":
                fill = fill or "E5E7EB"
                for run in (r for p in target.paragraphs for r in p.runs):
                    run.bold = True
            if fill:
                _shade(target._tc.get_or_add_tcPr(), fill)
        if rows[0].get("content") and all(
            c.get("type") == "tableHeader" for c in rows[0]["content"]
        ):
            repeat = OxmlElement("w:tblHeader")
            table.rows[0]._tr.get_or_add_trPr().append(repeat)
        if parent is self.document:
            parent.add_paragraph().paragraph_format.space_after = Pt(4)

    def _image(self, node, parent):
        attrs = node.get("attrs") or {}
        path = asset(self.assets, attrs.get("asset"))
        if path is None:
            return
        paragraph = parent.add_paragraph()
        if attrs.get("align") in _ALIGN:
            paragraph.alignment = _ALIGN[attrs["align"]]
        shape = paragraph.add_run().add_picture(str(path))
        wanted = number(attrs.get("width"))
        width = Emu(int(wanted * _PIXEL)) if wanted else shape.width
        width = min(width, self.text_width)
        shape.height = Emu(int(shape.height * width / shape.width))
        shape.width = Emu(int(width))
        shape._inline.docPr.set("descr", clean(attrs.get("alt")))

    # --- words

    def _inline(self, paragraph, nodes, change):
        for node in nodes:
            if node.get("type") == "hardBreak":
                self._run(paragraph, "", _change(node) or change).add_break()
                continue
            if node.get("type") != "text":
                continue
            marks = {m["type"]: m.get("attrs") or {} for m in node.get("marks") or []}
            place = paragraph
            href = marks.get("link", {}).get("href")
            if href and re.match(r"(https?|mailto|tel):", href, re.IGNORECASE):
                place = _hyperlink(paragraph, href)
            run = self._run(paragraph, node.get("text"), _change(node) or change, place=place)
            _format(run, marks)
            for comment in (m for m in node.get("marks") or [] if m["type"] == "comment"):
                anchor = (comment.get("attrs") or {}).get("id")
                if anchor in self.comments:
                    self.commented.setdefault(anchor, []).append(run)

    def _run(self, paragraph, text, change, place=None) -> Run:
        """Add a run, inside of a tracked change if it belongs to one."""
        run = paragraph.add_run(clean(text))
        parent = place if place is not None and place is not paragraph else None
        if parent is not None:
            parent.append(run._r)
        if change:
            wrapper = self._change_element(change)
            run._r.addprevious(wrapper)
            wrapper.append(run._r)
            if change[0] == "deletion":
                for element in run._r.findall(qn("w:t")):
                    element.tag = qn("w:delText")
        return run

    def _change_element(self, change):
        kind, key = change
        self.changes += 1
        about = self.suggestions.get(str(key)) or {}
        element = OxmlElement("w:ins" if kind == "insertion" else "w:del")
        element.set(qn("w:id"), str(self.changes))
        element.set(qn("w:author"), clean(about.get("author")) or "DMDEGPT")
        element.set(qn("w:date"), _date(about.get("at")).strftime("%Y-%m-%dT%H:%M:%SZ"))
        return element

    def _write_comments(self):
        for anchor, runs in self.commented.items():
            thread = self.comments[anchor]
            for entry in thread["entries"]:
                author = clean(entry.get("author")) or "?"
                initials = "".join(word[0] for word in author.split())[:3].upper()
                made = self.document.add_comment(
                    runs, text=clean(entry.get("text")), author=author, initials=initials
                )
                made._comment_elm.set(
                    qn("w:date"), _date(entry.get("at")).strftime("%Y-%m-%dT%H:%M:%SZ")
                )


def _change(node) -> tuple[str, object] | None:
    for mark in node.get("marks") or []:
        if mark["type"] in _CHANGES:
            return mark["type"], (mark.get("attrs") or {}).get("id")
    return None


def _date(value) -> datetime:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime(2000, 1, 1)


def _format(run: Run, marks: dict):
    font = run.font
    font.bold = True if "bold" in marks else None
    font.italic = True if "italic" in marks else None
    font.underline = True if "underline" in marks or "link" in marks else None
    font.strike = True if "strike" in marks else None
    font.subscript = True if "subscript" in marks else None
    font.superscript = True if "superscript" in marks else None
    if "code" in marks:
        font.name = "Consolas"
    style = marks.get("textStyle", {})
    if color := rgb(style.get("color"), "0F5CC0" if "link" in marks else None):
        font.color.rgb = RGBColor.from_string(color)
    if family := clean(style.get("fontFamily")):
        font.name = family.split(",")[0].strip("\"' ")
    if size := number(re.sub(r"[^\d.]", "", str(style.get("fontSize") or ""))):
        in_pixels = str(style["fontSize"]).endswith("px")
        font.size = Pt(round(min(200, size * (0.75 if in_pixels else 1)) * 2) / 2)
    if "highlight" in marks:
        _shade(run._r.get_or_add_rPr(), rgb(marks["highlight"].get("color"), "FEF08A"))


def _shade(properties, fill: str):
    shade = OxmlElement("w:shd")
    shade.set(qn("w:val"), "clear")
    shade.set(qn("w:color"), "auto")
    shade.set(qn("w:fill"), fill)
    properties.append(shade)


def _hyperlink(paragraph, address: str):
    link = OxmlElement("w:hyperlink")
    kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
    link.set(qn("r:id"), paragraph.part.relate_to(clean(address), kind, is_external=True))
    paragraph._p.append(link)
    return link


def _field(paragraph, code: str):
    for kind, text in (("begin", None), (None, code), ("end", None)):
        run = paragraph.add_run()._r
        if kind:
            element = OxmlElement("w:fldChar")
            element.set(qn("w:fldCharType"), kind)
        else:
            element = OxmlElement("w:instrText")
            element.text = text
        run.append(element)


def _bottom_line(paragraph):
    borders = OxmlElement("w:pBdr")
    line = OxmlElement("w:bottom")
    for name, value in (("val", "single"), ("sz", "6"), ("space", "1"), ("color", "9CA3AF")):
        line.set(qn(f"w:{name}"), value)
    borders.append(line)
    paragraph._p.get_or_add_pPr().append(borders)


def _set_numbering(paragraph, number_id: int):
    properties = paragraph._p.get_or_add_pPr().get_or_add_numPr()
    properties.get_or_add_ilvl().val = 0
    properties.get_or_add_numId().val = number_id


def _drop_first_paragraph(cell):
    """Word gives every cell an empty paragraph, which the content comes after."""
    first = cell._tc.p_lst[0]
    if len(cell._tc.p_lst) > 1 and not first.r_lst and not len(first.findall(qn("w:ins"))):
        cell._tc.remove(first)
    if cell._tc[-1].tag == qn("w:tbl"):  # A cell has to end with a paragraph.
        cell.add_paragraph()


def _grid(rows: list) -> tuple[dict, int]:
    """Where each cell begins, with how many rows and columns it covers."""
    taken: set[tuple[int, int]] = set()
    spans, width = {}, 0
    for row, line in enumerate(rows):
        column = 0
        for cell in line.get("content") or []:
            while (row, column) in taken:
                column += 1
            attrs = cell.get("attrs") or {}
            across = int(max(1, number(attrs.get("colspan"), 1)))
            height = int(min(len(rows) - row, max(1, number(attrs.get("rowspan"), 1))))
            taken |= {(row + r, column + c) for r in range(height) for c in range(across)}
            spans[row, column] = (cell, height, across)
            column += across
            width = max(width, column)
    return spans, width
