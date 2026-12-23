"""What people make has to arrive in Office files, and come back from them."""

import json
import zipfile

import openpyxl
import pypdfium2 as pdfium
import pytest
from docx import Document
from PIL import Image
from pptx import Presentation
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Pt

from dmdeparser import office
from dmdeparser.blocks import ParseError
from dmdeparser.office import markdown_in

PICTURE = "0191d5a0-0000-7000-8000-000000000001"


def text(words, *marks):
    return {
        "type": "text",
        "text": words,
        "marks": [m if isinstance(m, dict) else {"type": m} for m in marks],
    }


def paragraph(*content, **attrs):
    return {"type": "paragraph", "attrs": attrs, "content": list(content)}


def mark(kind, **attrs):
    return {"type": kind, "attrs": attrs}


DOCUMENT = {
    "author": "Ana",
    "page": {
        "size": "Letter",
        "margin": 20,
        "header": "Bridge",
        "footer": "Draft",
        "numbers": True,
    },
    "suggestions": {"7": {"author": "Ben", "at": "2026-12-22T10:00:00Z"}},
    "comments": [
        {
            "anchor": "c1",
            "entries": [
                {"author": "Ben Ode", "text": "Is this final?", "at": "2026-12-22T10:00:00Z"},
                {"author": "Ana", "text": "Yes.", "at": "2026-12-22T11:00:00Z"},
            ],
        }
    ],
    "doc": {
        "type": "doc",
        "content": [
            {"type": "heading", "attrs": {"level": 1}, "content": [text("Report")]},
            paragraph(
                text("Bold", "bold"),
                text(" and "),
                text("red", mark("textStyle", color="#cc0000", fontSize="16pt")),
                text(" and "),
                text("a link", mark("link", href="https://intranet.example/x")),
                textAlign="center",
            ),
            paragraph(
                text("The budget is "),
                text("41", mark("deletion", id=7)),
                text("43", mark("insertion", id=7)),
                text(" million", mark("comment", id="c1")),
            ),
            {
                "type": "orderedList",
                "attrs": {"start": 3},
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            paragraph(text("Third")),
                            {
                                "type": "bulletList",
                                "content": [
                                    {"type": "listItem", "content": [paragraph(text("Inside"))]}
                                ],
                            },
                        ],
                    },
                    {"type": "listItem", "content": [paragraph(text("Fourth"))]},
                ],
            },
            {
                "type": "table",
                "content": [
                    {
                        "type": "tableRow",
                        "content": [
                            {"type": "tableHeader", "content": [paragraph(text("Part"))]},
                            {"type": "tableHeader", "content": [paragraph(text("Cost"))]},
                        ],
                    },
                    {
                        "type": "tableRow",
                        "content": [
                            {
                                "type": "tableCell",
                                "attrs": {"colspan": 2},
                                "content": [paragraph(text("Everything"))],
                            }
                        ],
                    },
                ],
            },
            {"type": "image", "attrs": {"asset": PICTURE, "alt": "A plan", "width": 200}},
            {"type": "codeBlock", "content": [{"type": "text", "text": "a = 1\nb = 2"}]},
            {"type": "pageBreak"},
            {"type": "blockquote", "content": [paragraph(text("Quoted"))]},
        ],
    },
}

SLIDES = {
    "author": "Ana",
    "theme": {
        "background": "#ffffff",
        "surface": "#f1f5f9",
        "text": "#111827",
        "accent": "#0f766e",
        "onAccent": "#ffffff",
        "series": ["#0f766e", "#d97706"],
        "font": "Calibri",
    },
    "slides": [
        {
            "notes": "Say hello.",
            "elements": [
                {"type": "text", "role": "title", "x": 60, "y": 40, "w": 1160, "h": 90,
                 "text": "Bridge repair", "size": 44, "bold": True, "color": "accent"},
                {"type": "text", "role": "body", "x": 60, "y": 160, "w": 560, "h": 300,
                 "text": "First\n\tInside\nSecond", "size": 26, "bullets": True},
                {"type": "chart", "x": 660, "y": 160, "w": 560, "h": 400,
                 "chart": {"type": "bar", "title": "Cost", "categories": ["2025", "2026"],
                           "series": [{"name": "Plan", "values": [3, 4]},
                                      {"name": "Real", "values": [3, None]}]}},
                {"type": "image", "x": 60, "y": 480, "w": 200, "h": 200, "asset": PICTURE},
                {"type": "shape", "shape": "ellipse", "x": 300, "y": 500, "w": 120, "h": 120,
                 "fill": "accent", "text": "Go"},
            ],
        },
        {
            "background": "#0f172a",
            "elements": [
                {"type": "table", "x": 60, "y": 60, "w": 800, "h": 200, "header": True,
                 "rows": [["Part", "Cost"], ["Deck", "12"]]},
            ],
        },
    ],
}  # fmt: skip

SHEET = {
    "charts": [
        {
            "sheet": "s1",
            "type": "bar",
            "title": "Cost",
            "range": {"startRow": 0, "endRow": 2, "startColumn": 0, "endColumn": 1},
        }
    ],
    "workbook": {
        "styles": {"b": {"bl": 1, "bg": {"rgb": "#ffee00"}, "n": {"pattern": "0.00"}}},
        "sheetOrder": ["s1", "s2"],
        "sheets": {
            "s1": {
                "name": "Costs/2026",
                "cellData": {
                    "0": {"0": {"v": "Part", "s": "b"}, "1": {"v": "Cost"}, "2": {"v": "Double"}},
                    "1": {"0": {"v": "=Deck", "t": 1}, "1": {"v": 12.5, "t": 2, "s": "b"},
                          "2": {"v": 25, "t": 2, "f": "=B2*2", "si": "x"}},
                    "2": {"0": {"v": "007", "t": 1}, "1": {"v": 4, "t": 2},
                          "2": {"v": 8, "t": 2, "si": "x"}},
                    "3": {"0": {"v": 1, "t": 3}},
                },
                "mergeData": [{"startRow": 4, "endRow": 4, "startColumn": 0, "endColumn": 2}],
                "columnData": {"0": {"w": 180}},
                "freeze": {"xSplit": 0, "ySplit": 1, "startRow": 1, "startColumn": -1},
            },
            "s2": {"name": "Empty", "cellData": {}},
        },
        "resources": [
            {
                "name": "SHEET_FILTER_PLUGIN",
                "data": json.dumps(
                    {"s1": {"ref": {"startRow": 0, "endRow": 2, "startColumn": 0, "endColumn": 2}}}
                ),
            }
        ],
    },
}  # fmt: skip


@pytest.fixture
def made(tmp_path):
    (tmp_path / "assets").mkdir()
    Image.new("RGB", (400, 200), "teal").save(tmp_path / "assets" / PICTURE, "PNG")

    def make(content, kind, target):
        output = tmp_path / f"{kind}-{target}"
        output.mkdir()
        office.export(
            content,
            kind=kind,
            target=target,
            title="The title",
            assets=tmp_path / "assets",
            output=output,
        )
        assert [item.name for item in output.iterdir()] == ["file"]
        return output / "file"

    return make


@pytest.fixture
def load(tmp_path):
    def load(path, extension):
        output = tmp_path / f"loaded-{extension}"
        output.mkdir()
        office.load(path, extension=extension, output=output)
        return json.loads((output / "content.json").read_text()), output / "assets"

    return load


def test_a_word_file_has_everything_from_the_editor(made):
    document = Document(str(made(DOCUMENT, "document", "docx")))
    assert document.core_properties.title == "The title"
    assert document.paragraphs[0].style.name == "Heading 1"
    section = document.sections[0]
    assert (round(section.page_width.mm), round(section.left_margin.mm)) == (216, 20)
    assert section.header.paragraphs[0].text == "Bridge"
    assert "PAGE" in section.footer._element.xml
    assert [(c.author, c.text) for c in document.comments] == [
        ("Ben Ode", "Is this final?"),
        ("Ana", "Yes."),
    ]
    xml = document.element.xml
    assert "<w:delText>41</w:delText>" in xml
    assert 'w:author="Ben"' in xml
    assert document.tables[0].cell(1, 0)._tc is document.tables[0].cell(1, 1)._tc
    assert len(document.inline_shapes) == 1


def test_a_word_file_comes_back_as_it_was(made, load):
    content, assets = load(made(DOCUMENT, "document", "docx"), "docx")
    blocks = content["doc"]["content"]
    kinds = [b["type"] for b in blocks if b.get("content") or b["type"] in {"image", "pageBreak"}]
    assert kinds == [
        "heading",
        "paragraph",
        "paragraph",
        "orderedList",
        "table",
        "image",
        "paragraph",  # Word knows no code blocks.
        "pageBreak",
        "blockquote",
    ]
    styled = blocks[1]
    assert styled["attrs"]["textAlign"] == "center"
    marks = {
        n["text"]: {m["type"]: m.get("attrs") for m in n.get("marks", [])}
        for n in styled["content"]
    }
    assert "bold" in marks["Bold"]
    assert marks["red"]["textStyle"] == {"color": "#cc0000", "fontSize": "16pt"}
    assert marks["a link"]["link"] == {"href": "https://intranet.example/x"}
    changed = {m["type"]: n["text"] for n in blocks[2]["content"] for m in n.get("marks", [])}
    assert changed == {"deletion": "41", "insertion": "43", "comment": " million"}
    assert {s["author"] for s in content["suggestions"].values()} == {"Ben"}
    assert [c["entries"][0]["text"] for c in content["comments"]] == ["Is this final?", "Yes."]
    first = blocks[3]["content"][0]["content"]
    assert [n["type"] for n in first] == ["paragraph", "bulletList"]
    assert content["page"] == {
        "size": "Letter",
        "landscape": False,
        "margin": 20,
        "header": "Bridge",
        "footer": "Draft",
        "numbers": True,
    }
    image = next(b for b in blocks if b["type"] == "image")
    assert image["attrs"]["width"] == 200
    assert (assets / image["attrs"]["asset"]).is_file()
    table = next(b for b in blocks if b["type"] == "table")
    assert table["content"][0]["content"][0]["type"] == "tableHeader"
    assert table["content"][1]["content"][0]["attrs"]["colspan"] == 2


@pytest.mark.parametrize(
    ("content", "kind", "words"),
    [
        (DOCUMENT, "document", "Everything"),
        (SLIDES, "slides", "Bridge repair"),
        (SHEET, "sheet", "12.50"),
    ],
)
def test_a_pdf_shows_the_content(made, content, kind, words):
    document = pdfium.PdfDocument(made(content, kind, "pdf"))
    assert words in "".join(page.get_textpage().get_text_range() for page in document)


def test_text_formats(made):
    markdown = made(DOCUMENT, "document", "md").read_text()
    assert markdown.startswith("# Report\n")
    assert "**Bold**" in markdown
    assert "The budget is 43 million" in markdown  # As if the change were accepted.
    assert "3. Third\n   - Inside\n4. Fourth" in markdown
    assert "| Part | Cost |\n| --- | --- |" in markdown
    assert "**" not in made(DOCUMENT, "document", "txt").read_text()


def test_a_presentation_can_be_edited_in_powerpoint_and_comes_back(made, load):
    path = made(SLIDES, "slides", "pptx")
    deck = Presentation(str(path))
    first = deck.slides[0]
    assert first.shapes.title.text == "Bridge repair"
    assert first.notes_slide.notes_text_frame.text == "Say hello."
    chart = next(s.chart for s in first.shapes if s.has_chart)
    assert list(chart.plots[0].categories) == ["2025", "2026"]
    content, _ = load(path, "pptx")
    slide, second = content["slides"]
    elements = {e["type"]: e for e in slide["elements"] if e.get("role") != "title"}
    assert elements["text"]["text"] == "First\n\tInside\nSecond"
    assert elements["text"]["bullets"] is True
    assert elements["chart"]["chart"]["series"][1] == {"name": "Real", "values": [3.0, None]}
    assert elements["shape"]["shape"] == "ellipse"
    title = next(e for e in slide["elements"] if e.get("role") == "title")
    assert (title["x"], title["w"], title["size"]) == (60, 1160, 44)
    assert second["background"] == "#0f172a"
    assert second["elements"][0]["rows"] == [["Part", "Cost"], ["Deck", "12"]]


def test_a_presentation_brings_its_own_colours(tmp_path, load):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[5])
    slide.shapes.title.text = "Hello"
    slide.shapes.title.text_frame.paragraphs[0].runs[
        0
    ].font.color.theme_color = MSO_THEME_COLOR.ACCENT_2
    box = slide.shapes.add_shape(MSO_SHAPE.OVAL, 0, 0, Pt(90), Pt(90))
    box.text_frame.text = "Go"
    path = tmp_path / "own.pptx"
    deck.save(str(path))
    content = load(path, "pptx")[0]
    theme = content["theme"]
    # These are the colours of the empty presentation of python-pptx.
    assert (theme["background"], theme["text"], theme["accent"]) == (
        "#ffffff",
        "#000000",
        "#4f81bd",
    )
    title, shape = content["slides"][0]["elements"]
    assert title["color"] == "#c0504d"
    assert (shape["fill"], shape["color"]) == ("accent", "onAccent")


def test_the_lines_of_a_table_have_the_colour_of_the_slide(made):
    theme = {"background": "#111827", "text": "#ffffff", "accent": "#7cb0f5"}
    table = {"type": "table", "x": 0, "y": 0, "w": 200, "h": 80, "rows": [["A"], ["1"]]}
    content = {"theme": theme, "slides": [{"elements": [table]}]}
    [shape] = Presentation(made(content, "slides", "pptx").open("rb")).slides[0].shapes
    about = shape.table.cell(1, 0)._tc.tcPr
    names = [one.tag.split("}")[1] for one in about]
    assert names == ["lnL", "lnR", "lnT", "lnB", "solidFill"]
    assert about[0][0][0].get("val") == "111827"


def test_a_chart_leaves_out_a_column_of_words(made):
    rows = [["Month", "Team", "Cost"], ["Jan", "North", 1], ["Feb", "South", 2]]
    cells = {y: {x: {"v": v} for x, v in enumerate(row)} for y, row in enumerate(rows)}
    area = {"startRow": 0, "endRow": 2, "startColumn": 0, "endColumn": 2}
    content = {
        "charts": [{"sheet": "s", "type": "bar", "range": area}],
        "workbook": {"sheetOrder": ["s"], "sheets": {"s": {"name": "S", "cellData": cells}}},
    }
    sheet = openpyxl.load_workbook(made(content, "sheet", "xlsx").open("rb"))["S"]
    assert [one.val.numRef.f for one in sheet._charts[0].series] == ["S!$C$2:$C$3"]


def test_a_spreadsheet_keeps_values_formulas_and_looks(made, load):
    path = made(SHEET, "sheet", "xlsx")
    sheet = openpyxl.load_workbook(path.open("rb"))["Costs 2026"]
    assert (sheet["C2"].value, sheet["C3"].value) == ("=B2*2", "=B3*2")
    assert (sheet["A2"].value, sheet["A2"].data_type) == ("=Deck", "s")
    assert sheet["A3"].value == "007"
    assert sheet["A4"].value is True
    assert sheet["B2"].number_format == "0.00"
    assert len(sheet._charts) == 1
    # Programs that calculate nothing, such as a preview, still show the results.
    assert openpyxl.load_workbook(path.open("rb"), data_only=True)["Costs 2026"]["C2"].value == 25
    workbook = load(path, "xlsx")[0]["workbook"]
    back = workbook["sheets"]["sheet-1"]
    assert back["cellData"]["1"]["2"] | {"s": 0} == {"f": "=B2*2", "v": 25, "t": 2, "s": 0}
    look = workbook["styles"][back["cellData"]["1"]["1"]["s"]]
    assert (look["bl"], look["bg"]["rgb"], look["n"]["pattern"]) == (1, "#ffee00", "0.00")
    assert back["columnData"]["0"]["w"] == pytest.approx(180, abs=3)
    assert back["freeze"]["ySplit"] == 1
    assert back["mergeData"] == SHEET["workbook"]["sheets"]["s1"]["mergeData"]
    assert "endColumn" in workbook["resources"][0]["data"]


def test_csv_in_both_directions(made, load, tmp_path):
    text = made(SHEET, "sheet", "csv").read_text(encoding="utf-8-sig")
    assert text.splitlines()[1] == "=Deck,12.5,25"
    source = tmp_path / "data.csv"
    source.write_text("Name;Count\nAna;12\nBen;007\nCem;0.5\n")
    cells = load(source, "csv")[0]["workbook"]["sheets"]["sheet-1"]["cellData"]
    assert cells["1"]["1"] == {"v": 12, "t": 2}
    assert cells["2"]["1"] == {"v": "007", "t": 1}
    assert cells["3"]["1"] == {"v": 0.5, "t": 2}


def test_markdown_becomes_a_document():
    doc = markdown_in.to_doc(
        "# Title\n\nSome **bold *both*** text.\n\n1. One\n   - Two\n\n"
        "| A | B |\n|---|---|\n| 1 | 2 |\n\n```py\nx = 1\n```\n\n<script>alert(1)</script>\n"
    )
    assert [b["type"] for b in doc["content"]] == [
        "heading",
        "paragraph",
        "orderedList",
        "table",
        "codeBlock",
        "paragraph",
    ]
    assert doc["content"][1]["content"][2]["marks"] == [{"type": "bold"}, {"type": "italic"}]
    # HTML in the text stays text.
    assert doc["content"][-1]["content"][0]["text"].startswith("<script>")


def test_an_empty_text_is_still_a_document():
    assert markdown_in.to_doc("")["content"] == [{"type": "paragraph"}]


@pytest.mark.parametrize("extension", ["docx", "pptx", "xlsx"])
def test_damaged_files_are_refused(load, tmp_path, extension):
    broken = tmp_path / "broken"
    broken.write_bytes(b"\xd0\xcf\x11\xe0 not an archive")
    with pytest.raises(ParseError):
        load(broken, extension)


def test_a_file_that_unpacks_to_an_enormous_size_is_refused(load, tmp_path):
    bomb = tmp_path / "bomb"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"\0" * 80_000_000)
    with pytest.raises(ParseError, match="unreasonable size"):
        load(bomb, "docx")


def test_the_name_of_a_picture_cannot_lead_out_of_the_folder(made):
    content = {"doc": {"content": [{"type": "image", "attrs": {"asset": "../../etc/passwd"}}]}}
    assert not Document(str(made(content, "document", "docx"))).inline_shapes
