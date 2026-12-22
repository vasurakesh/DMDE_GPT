"""PowerPoint files from the slide editor. A slide measures 1280 by 720 units."""

from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from .common import asset, clean, number, rgb

UNIT = 9525  # EMU, one pixel at 96 dots per inch.
WIDTH, HEIGHT = 1280, 720
_ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
_ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
_CHARTS = {
    "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "horizontal": XL_CHART_TYPE.BAR_CLUSTERED,
    "stacked": XL_CHART_TYPE.COLUMN_STACKED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "area": XL_CHART_TYPE.AREA_STACKED,
    "pie": XL_CHART_TYPE.PIE,
    "doughnut": XL_CHART_TYPE.DOUGHNUT,
}
_SHAPES = {
    "rect": MSO_SHAPE.RECTANGLE,
    "roundRect": MSO_SHAPE.ROUNDED_RECTANGLE,
    "ellipse": MSO_SHAPE.OVAL,
    "arrow": MSO_SHAPE.RIGHT_ARROW,
}
TITLE_ONLY = 5
BLANK = 6


def write(content: dict, path: Path, *, title: str, assets: Path):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Emu(WIDTH * UNIT), Emu(HEIGHT * UNIT)
    deck.core_properties.title = clean(title)
    deck.core_properties.author = clean(content.get("author"))
    theme = content.get("theme") or {}
    for about in content.get("slides") or []:
        _Slide(deck, about, theme, assets)
    deck.save(path)


class _Slide:
    def __init__(self, deck, about: dict, theme: dict, assets: Path):
        self.theme, self.assets = theme, assets
        elements = about.get("elements") or []
        titles = [e for e in elements if e.get("type") == "text" and e.get("role") == "title"]
        layout = deck.slide_layouts[TITLE_ONLY if titles else BLANK]
        self.slide = deck.slides.add_slide(layout)
        fill = self.slide.background.fill
        fill.solid()
        fill.fore_color.rgb = self._color(about.get("background"), "background")
        for element in elements:
            kind = element.get("type")
            if kind == "text":
                self._text(element, is_title=bool(titles) and element is titles[0])
            elif kind == "image":
                self._image(element)
            elif kind == "chart":
                self._chart(element)
            elif kind == "table":
                self._table(element)
            elif kind == "shape":
                self._shape(element)
        if notes := clean(about.get("notes")).strip():
            self.slide.notes_slide.notes_text_frame.text = notes

    def _color(self, value, fallback: str) -> RGBColor:
        """A name of the theme, such as accent, or a colour of its own."""
        found = rgb(self.theme.get(value or "")) or rgb(value) or rgb(self.theme.get(fallback))
        return RGBColor.from_string(found or ("FFFFFF" if fallback == "background" else "111827"))

    def _box(self, element) -> tuple:
        x, y = number(element.get("x")), number(element.get("y"))
        w, h = max(1.0, number(element.get("w"), 100)), max(1.0, number(element.get("h"), 40))
        return tuple(Emu(round(value * UNIT)) for value in (x, y, w, h))

    def _text(self, element, *, is_title: bool):
        x, y, w, h = self._box(element)
        if is_title:
            shape = self.slide.shapes.title
            shape.left, shape.top, shape.width, shape.height = x, y, w, h
        else:
            shape = self.slide.shapes.add_textbox(x, y, w, h)
        if element.get("fill"):
            shape.fill.solid()
            shape.fill.fore_color.rgb = self._color(element["fill"], "surface")
        self._words(shape.text_frame, element, "text")

    def _words(self, frame, element, fallback):
        frame.word_wrap = True
        frame.auto_size = None
        frame.vertical_anchor = _ANCHOR.get(element.get("valign"), MSO_ANCHOR.TOP)
        for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
            setattr(frame, side, Emu(8 * UNIT))
        size = number(element.get("size"), 24)
        for index, line in enumerate(clean(element.get("text")).split("\n")):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            words = line.lstrip("\t")
            level = min(4, len(line) - len(words))
            paragraph.alignment = _ALIGN.get(element.get("align"), PP_ALIGN.LEFT)
            paragraph.line_spacing = 1.1
            paragraph.level = level
            _bullet(paragraph, level, size, bool(element.get("bullets")) and bool(words))
            run = paragraph.add_run()
            run.text = words
            run.font.size = Pt(round(size * 0.75 * (0.88**level) * 2) / 2)
            run.font.bold, run.font.italic = bool(element.get("bold")), bool(element.get("italic"))
            run.font.color.rgb = self._color(element.get("color"), fallback)
            run.font.name = clean(self.theme.get("font")) or "Calibri"

    def _image(self, element):
        path = asset(self.assets, element.get("asset"))
        if path is None:
            return
        x, y, w, h = self._box(element)
        picture = self.slide.shapes.add_picture(str(path), x, y)
        picture._element.nvPicPr.cNvPr.set("descr", clean(element.get("alt")))
        # As the editor shows it: whole, and in the middle of its box.
        scale = min(w / picture.width, h / picture.height)
        width, height = int(picture.width * scale), int(picture.height * scale)
        picture.left, picture.top = x + (w - width) // 2, y + (h - height) // 2
        picture.width, picture.height = width, height

    def _chart(self, element):
        about = element.get("chart") or {}
        categories = [clean(c) for c in about.get("categories") or []]
        series = about.get("series") or []
        if not categories or not series or about.get("type") not in _CHARTS:
            return
        data = CategoryChartData()
        data.categories = categories
        for index, one in enumerate(series, 1):
            values = [number(v, None) if v not in {None, ""} else None for v in one["values"]]
            values = (values + [None] * len(categories))[: len(categories)]
            data.add_series(clean(one.get("name")) or f"Series {index}", values)
        chart = self.slide.shapes.add_chart(_CHARTS[about["type"]], *self._box(element), data).chart
        is_round = about["type"] in {"pie", "doughnut"}
        chart.has_title = bool(clean(about.get("title")))
        if chart.has_title:
            chart.chart_title.text_frame.text = clean(about["title"])
        chart.has_legend = is_round or len(series) > 1
        if chart.has_legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.include_in_layout = False
        chart.font.size = Pt(12)
        chart.font.color.rgb = self._color("text", "text")
        colors = self.theme.get("series") or ["#0f766e"]
        for index, one in enumerate(chart.plots[0].series):
            if is_round:
                for place in range(len(categories)):
                    point = one.points[place].format.fill
                    point.solid()
                    point.fore_color.rgb = self._color(colors[place % len(colors)], "accent")
            elif about["type"] == "line":
                one.format.line.color.rgb = self._color(colors[index % len(colors)], "accent")
                one.smooth = False
            else:
                one.format.fill.solid()
                one.format.fill.fore_color.rgb = self._color(colors[index % len(colors)], "accent")

    def _table(self, element):
        rows = element.get("rows") or []
        width = max((len(row) for row in rows), default=0)
        if not width:
            return
        x, y, w, h = self._box(element)
        table = self.slide.shapes.add_table(len(rows), width, x, y, w, h).table
        has_header = element.get("header", True)
        table.first_row = bool(has_header)
        for row_index, row in enumerate(rows):
            for column in range(width):
                cell = table.cell(row_index, column)
                is_header = has_header and row_index == 0
                look = {
                    "text": row[column] if column < len(row) else "",
                    "size": number(element.get("size"), 18),
                    "bold": is_header,
                    "color": "onAccent" if is_header else "text",
                    "valign": "middle",
                }
                self._words(cell.text_frame, look, "text")
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.fill.solid()
                name = "accent" if is_header else ("surface" if row_index % 2 else "background")
                cell.fill.fore_color.rgb = self._color(name, "background")
                self._border(cell)

    def _border(self, cell):
        """Thin lines in the colour of the slide, where PowerPoint would draw white ones."""
        about = cell._tc.get_or_add_tcPr()
        for place, side in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
            line = about.makeelement(qn(side), {"w": str(UNIT)})
            fill = line.makeelement(qn("a:solidFill"), {})
            color = str(self._color("background", "background"))
            fill.append(fill.makeelement(qn("a:srgbClr"), {"val": color}))
            line.append(fill)
            about.insert(place, line)

    def _shape(self, element):
        x, y, w, h = self._box(element)
        if element.get("shape") == "line":
            line = self.slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x, y, x + w, y + h)
            stroke = element.get("stroke") or element.get("fill")
            line.line.color.rgb = self._color(stroke, "accent")
            line.line.width = Pt(2)
            return
        kind = _SHAPES.get(element.get("shape"), MSO_SHAPE.RECTANGLE)
        shape = self.slide.shapes.add_shape(kind, x, y, w, h)
        shape.shadow.inherit = False
        shape.fill.solid()
        shape.fill.fore_color.rgb = self._color(element.get("fill"), "accent")
        if element.get("stroke"):
            shape.line.color.rgb = self._color(element["stroke"], "accent")
        else:
            shape.line.fill.background()
        if element.get("text"):
            look = {"align": "center", "valign": "middle", "color": "onAccent"} | element
            self._words(shape.text_frame, look, "onAccent")


def _bullet(paragraph, level: int, size: float, has_bullet: bool):
    properties = paragraph._p.get_or_add_pPr()
    if not has_bullet:
        properties.set("marL", str(round(level * size * UNIT)))
        properties.set("indent", "0")
        properties.append(properties.makeelement(qn("a:buNone"), {}))
        return
    indent = round(size * UNIT)
    properties.set("marL", str(indent * (level + 1)))
    properties.set("indent", str(-indent))
    properties.append(properties.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
    properties.append(properties.makeelement(qn("a:buChar"), {"char": "•"}))
