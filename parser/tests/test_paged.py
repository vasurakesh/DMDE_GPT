"""PDF, scans and Office files, with the real models and LibreOffice. These take a while."""

import json
import multiprocessing
import os
import time
from pathlib import Path

import pypdfium2 as pdfium
import pytest

from dmdeparser import service
from dmdeparser.blocks import ParseError
from dmdeparser.convert import parse

DOCUMENTS = Path(
    os.environ.get("TEST_DOCUMENTS", Path(__file__).parents[2] / "evaluation" / "documents")
)


def read(path, output, max_pages=50):
    extension = path.name.rpartition(".")[2]
    return parse(path, extension=extension, output=output, languages=["eng"], max_pages=max_pages)


def test_pdf_gives_pages_places_and_tables(tmp_path):
    document = read(DOCUMENTS / "travel-policy.pdf", tmp_path)
    assert [p.number for p in document.pages] == [1, 2, 3]
    assert sorted(p.name for p in (tmp_path / "pages").iterdir()) == ["1.webp", "2.webp", "3.webp"]
    assert document.blocks[0].type == "heading"
    [table] = [b for b in document.blocks if b.type == "table"]
    assert table.page == 2
    for block in document.blocks:
        assert 1 <= block.page <= 3
        for left, top, right, bottom in block.boxes:
            assert 0 <= left < right <= 1
            assert 0 <= top < bottom <= 1


def test_a_scan_is_read_with_ocr(tmp_path):
    with_text = pdfium.PdfDocument(DOCUMENTS / "safety-memo-scanned.pdf")
    assert not with_text[0].get_textpage().get_text_bounded().strip()
    document = read(DOCUMENTS / "safety-memo-scanned.pdf", tmp_path)
    assert len(" ".join(b.text for b in document.blocks).split()) > 30


def test_word_files_get_pages(tmp_path):
    document = read(DOCUMENTS / "employee-handbook.docx", tmp_path)
    assert document.pages
    assert document.metadata["kind"] == "office"
    assert any("annual leave" in b.text.lower() for b in document.blocks)


def test_limits_and_damage(tmp_path):
    with pytest.raises(ParseError, match="more than 2 pages"):
        read(DOCUMENTS / "travel-policy.pdf", tmp_path, max_pages=2)
    broken = tmp_path / "broken.pdf"
    broken.write_bytes((DOCUMENTS / "travel-policy.pdf").read_bytes()[:900])
    with pytest.raises(ParseError, match="damaged"):
        read(broken, tmp_path)


def test_the_service_answers_and_survives_a_bad_file(tmp_path, monkeypatch):
    def job(name, data, extension):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "input").write_bytes(data)
        request = {
            "extension": extension,
            "languages": ["eng"],
            "max_pages": 10,
            "timeout_seconds": 100,
        }
        (folder / "request.json").write_text(json.dumps(request))
        (folder / "ready").touch()
        return folder

    monkeypatch.setattr(service, "JOBS", tmp_path)
    monkeypatch.setattr(service, "POLL_SECONDS", 0.05)
    bad = job("a", b"PK\x03\x04", "docx")
    good = job("b", b"# Title\n\nText.", "md")
    # Not a daemon, because the service starts a process of its own.
    process = multiprocessing.get_context("fork").Process(target=service.main)
    process.start()
    try:
        end = time.monotonic() + 60
        while time.monotonic() < end and not (good / "done").exists():
            time.sleep(0.1)
        assert (bad / "done").read_text() == "error\nThis file is damaged."
        assert (good / "done").read_text() == "ok"
        parsed = json.loads((good / "output" / "document.json").read_text())
        assert [b["text"] for b in parsed["blocks"]] == ["Title", "Text."]
    finally:
        for child in multiprocessing.active_children():
            child.terminate()
