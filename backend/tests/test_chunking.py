import pytest

from core.tokens import estimate_tokens
from knowledge.chunking import split


def block(text, kind="text", level=None, page=1, boxes=()):
    return {"type": kind, "text": text, "level": level, "page": page, "boxes": list(boxes)}


def test_headings_start_sections_and_form_paths():
    sections = split(
        [
            block("Guide", "heading", 1),
            block("Intro."),
            block("Leave", "heading", 2),
            block("Twenty days."),
            block("Travel", "heading", 2),
            block("By train."),
            block("Annex", "heading", 1),
            block("Forms."),
        ],
        part_tokens=100,
        section_tokens=400,
    )
    assert [(s.heading_path, s.text) for s in sections] == [
        (["Guide"], "Intro."),
        (["Guide", "Leave"], "Twenty days."),
        (["Guide", "Travel"], "By train."),
        (["Annex"], "Forms."),
    ]


def test_a_part_stays_on_one_page_and_is_an_exact_piece_of_its_section():
    boxes = [[0.1, 0.8, 0.9, 0.9]], [[0.1, 0.1, 0.9, 0.2]]
    [section] = split(
        [
            block("End of the page.", boxes=boxes[0]),
            block("Start of the next.", page=2, boxes=boxes[1]),
            block("And more.", page=2, boxes=boxes[1]),
        ],
        part_tokens=300,
        section_tokens=1000,
    )
    assert [(p.page, p.boxes) for p in section.parts] == [(1, boxes[0]), (2, boxes[1])]
    assert section.parts[1].text == "Start of the next.\n\nAnd more."
    for part in section.parts:
        assert section.text[part.start : part.end] == part.text


@pytest.mark.parametrize(
    "text",
    [
        "One sentence here. " * 200,
        "word " * 2000,
        "x" * 5000,
        "这是一个很长的句子没有空格。" * 200,
    ],
)
def test_long_text_is_cut_without_losing_any(text):
    sections = split([block(text)], part_tokens=100, section_tokens=400)
    parts = [part for section in sections for part in section.parts]
    assert all(estimate_tokens(part.text) <= 110 for part in parts)
    assert "".join("".join(p.text.split()) for p in parts) == "".join(text.split())


def test_every_piece_of_a_long_table_keeps_the_column_names():
    head = "| City | Limit |\n| --- | --- |"
    rows = "\n".join(f"| City {n} | {n} |" for n in range(200))
    sections = split([block(f"{head}\n{rows}", "table")], part_tokens=150, section_tokens=600)
    parts = [part for section in sections for part in section.parts]
    assert len(parts) > 3
    assert all(part.text.startswith(head) for part in parts)


def test_nothing_gives_nothing():
    assert split([], part_tokens=100, section_tokens=400) == []
    assert split([block("Only a title", "heading", 1)], part_tokens=100, section_tokens=400) == []
