"""Formats that need neither LibreOffice nor the layout models."""

import zipfile

import openpyxl
import pytest

from dmdeparser import detect as detect_module
from dmdeparser.blocks import ParseError
from dmdeparser.convert import parse


@pytest.fixture
def read(tmp_path):
    def call(content, extension):
        path = tmp_path / "input"
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        document = parse(
            path, extension=extension, output=tmp_path, languages=["eng"], max_pages=10
        )
        return document, [(b.type, b.level, b.text) for b in document.blocks]

    return call


def test_markdown(read):
    _, blocks = read(
        "---\ntitle: x\n---\n# Plan\n\nSome *text*.\n\n- one\n  - two\n\n"
        "| A | B |\n|---|---|\n| 1 | 2 |\n\n```\ncode()\n```\n",
        "md",
    )
    assert blocks == [
        ("heading", 1, "Plan"),
        ("text", 0, "Some text ."),
        ("list", 0, "- one"),
        ("list", 0, "  - two"),
        ("table", 0, "| A | B |\n| --- | --- |\n| 1 | 2 |"),
        ("code", 0, "code()"),
    ]


def test_html_leaves_out_scripts_and_menus(read):
    document, blocks = read(
        "<html><head><title>Page</title></head><body><nav>Menu</nav><h2>Title</h2>"
        "<div>Loose <b>words</b><p>Paragraph</p></div><script>alert(1)</script></body></html>",
        "html",
    )
    assert document.metadata["title"] == "Page"
    assert blocks == [
        ("heading", 2, "Title"),
        ("text", 0, "Loose words"),
        ("text", 0, "Paragraph"),
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_in_old_encodings(read, encoding):
    assert read("Prüfung für alle".encode(encoding), "txt")[1] == [("text", 0, "Prüfung für alle")]


def test_csv_with_semicolons(read):
    _, blocks = read("City;Limit\nParis;1,200\nRome;900\n", "csv")
    assert "| Paris | 1,200 |" in blocks[-1][2]


def test_a_sheet_repeats_its_heading_row(read, tmp_path):
    book = openpyxl.Workbook()
    book.active.title = "Sites"
    book.active.append(["City", "Seats"])
    for number in range(60):
        book.active.append([f"City {number}", number])
    book.save(tmp_path / "book.xlsx")
    _, blocks = read((tmp_path / "book.xlsx").read_bytes(), "xlsx")
    assert blocks[0] == ("heading", 1, "Sites")
    tables = [text for kind, _, text in blocks if kind == "table"]
    assert len(tables) == 3
    assert all("| City | Seats |" in text for text in tables)
    assert "| City 59 | 59 |" in tables[-1]


def test_epub(read, tmp_path):
    with zipfile.ZipFile(tmp_path / "book.epub", "w") as archive:
        archive.writestr("mimetype", "application/epub+zip")
        archive.writestr(
            "META-INF/container.xml",
            '<container><rootfiles><rootfile full-path="OPS/p.opf"/></rootfiles></container>',
        )
        archive.writestr(
            "OPS/p.opf",
            "<package><metadata><dc:title>Novel</dc:title></metadata><manifest>"
            '<item id="b" href="two.xhtml"/><item id="a" href="one%20.xhtml"/></manifest>'
            '<spine><itemref idref="a"/><itemref idref="b"/></spine></package>',
        )
        archive.writestr("OPS/one .xhtml", "<h1>One</h1><p>First.</p>")
        archive.writestr("OPS/two.xhtml", "<h1>Two</h1><p>Second.</p>")
    document, blocks = read((tmp_path / "book.epub").read_bytes(), "epub")
    assert document.metadata["title"] == "Novel"
    assert [text for *_, text in blocks] == ["One", "First.", "Two", "Second."]


@pytest.mark.parametrize(
    ("content", "extension", "message"),
    [
        (b"", "txt", "empty"),
        (b"MZ\x90\x00", "exe", "not supported"),
        (b"\x00\x01\x02\x03", "txt", "not supported"),
        (b"PK\x03\x04 broken", "docx", "damaged"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 secret", "docx", "password"),
        (b"\x89PNG\r\n\x1a\n broken", "png", "image"),
        (b"   \n", "txt", "No text"),
    ],
)
def test_unusable_files_say_why(read, content, extension, message):
    with pytest.raises(ParseError, match=message):
        read(content, extension)


def test_a_zip_bomb_is_refused(read, tmp_path, monkeypatch):
    monkeypatch.setattr(detect_module, "MAX_UNPACKED_BYTES", 1_000_000)
    with zipfile.ZipFile(tmp_path / "bomb.docx", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"0" * 2_000_000)
    with pytest.raises(ParseError, match="unreasonable size"):
        read((tmp_path / "bomb.docx").read_bytes(), "docx")


def test_null_characters_are_removed(read):
    assert read(b"a\x00b", "txt")[1] == [("text", 0, "ab")]
