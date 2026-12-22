"""Makes a new artifact from a request in words, with or without documents."""

import random
import re

from knowledge.inference import InferenceError

from . import parts, slides
from .content import DIFFICULTIES, new_id
from .converter import to_document
from .material import Material, summary, unique
from .models import Artifact
from .writer import TEXT, UNUSABLE, WHOLE, Writer, choice, rows, shape

Kind = Artifact.Kind

_WHO = (
    "You work inside an organization and write for its people. Write in the language of the "
    "user's request."
)
STYLES = {
    "": "",
    "report": "a report: a summary first, then findings, then recommendations",
    "memo": "a memo: To, From, Date and Subject lines, then short paragraphs",
    "letter": "a formal letter",
    "minutes": "minutes of a meeting: decisions, then actions with who and by when",
    "summary": "a summary of the material in a few sections",
    "study_guide": (
        "a study guide: what to learn, the key terms with explanations, the main ideas section "
        "by section with an example each, common mistakes, and questions to check oneself"
    ),
}
LENGTHS = {
    "short": "Write about 300 words.",
    "medium": "Write about 800 words.",
    "long": "",
}


def make(writer: Writer, kind: str, prompt: str, options: dict, material: Material):
    """Gives a title and the content."""
    makers = {
        Kind.DOCUMENT: _document,
        Kind.SLIDES: _slides,
        Kind.SHEET: _sheet,
        Kind.WHITEBOARD: _whiteboard,
        Kind.DASHBOARD: _dashboard,
        Kind.APP: _app,
        Kind.CARDS: _cards,
        Kind.QUIZ: _quiz,
    }
    title, content = makers[kind](writer, prompt, options, material)
    title = " ".join(str(title or "").split()).strip("#* ") or prompt
    return title[:200], content


def ask(system: str, material: Material, request: str, *, end: str = "") -> list[dict]:
    return [
        {"role": "system", "content": f"{_WHO} {system}\n\n{material.rules}"},
        {"role": "user", "content": material.ask(request, end=end)},
    ]


# --- documents


def _document(writer, prompt, options, material):
    style = STYLES.get(options.get("style") or "", "")
    cite = (
        "After every statement from the passages, cite it, like [1] or [2][3]. "
        if material.passages
        else ""
    )
    system = (
        "You write complete, well organized documents in Markdown. Begin with the title as a "
        "level 1 heading. Use headings, lists and tables where they help the reader. Give only "
        f"the document, with no remarks before or after it. {cite}"
    )
    if style:
        system += f"This is {style}."
    if options.get("length") == "long":
        text = _long(writer, prompt, system, material)
    else:
        writer.step("Writing the document")
        length = LENGTHS.get(options.get("length"), LENGTHS["medium"])
        text = writer.text(ask(f"{system} {length}", material, prompt))
    text = material.cite(unfenced(text, "markdown"))
    found = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    writer.step("Setting up the document")
    return found and re.sub(r"[*_`]", "", found.group(1)), to_document(text)


def _long(writer, prompt, system, material) -> str:
    """One section at a time, so that the length does not depend on the model's limit."""
    writer.step("Planning the document")
    outline = writer.data(
        ask("You plan documents.", material, prompt, end="Give the title and the sections."),
        shape(title=TEXT, sections=rows(shape(heading=TEXT, about=TEXT), least=3, most=9)),
    )
    sections = outline["sections"]
    plan = "\n".join(f"{n}. {s['heading']}: {s['about']}" for n, s in enumerate(sections, 1))
    written = [f"# {outline['title']}"]
    for number, section in enumerate(sections, 1):
        writer.step(f"Writing section {number} of {len(sections)}")
        end = (
            f"The document “{outline['title']}” has these sections:\n{plan}\n\nWrite only section "
            f"{number}, “{section['heading']}”, in about 300 words. Do not repeat the heading or "
            "what belongs in other sections. Use only headings of level 3 inside it."
        )
        text = unfenced(writer.text(ask(system, material, prompt, end=end)), "markdown")
        text = re.sub(r"\A\s*#{1,6} .*\n", "", text + "\n")
        written.append(f"## {section['heading']}\n\n{text.strip()}")
    return "\n\n".join(written)


def unfenced(text: str, language: str) -> str:
    """Models like to put a whole answer in a code block."""
    found = re.fullmatch(rf"\s*```(?:{language}|md)?\s*\n(.*?)\n?```\s*", text, re.DOTALL)
    return found.group(1) if found else text


# --- slides


_LINES = rows(TEXT, most=6)
_CHART = shape(
    type=choice(*slides.CHART_TYPES),
    title=TEXT,
    categories=rows(TEXT, least=2, most=12),
    series=rows(shape(name=TEXT, values=rows({"type": "number"}, least=2, most=12)), most=4),
)
_PLACES = {
    "title": {"title": TEXT, "body": rows(TEXT, most=1)},
    "section": {"title": TEXT, "body": rows(TEXT, most=1)},
    "content": {"title": TEXT, "body": _LINES},
    "two": {"title": TEXT, "body": _LINES, "second": _LINES},
    "chart": {"title": TEXT, "body": rows(TEXT, most=4), "chart": _CHART},
    "table": {
        "title": TEXT,
        "table": shape(rows=rows(rows(TEXT, least=2, most=6), least=2, most=9)),
    },
    "quote": {"body": rows(TEXT, most=1), "second": rows(TEXT, most=1)},
}
SLIDE_RULES = (
    "You write slides for a presentation. A slide has a short title and at most six short points "
    "without final full stops, not paragraphs. The notes are what the speaker says, in full "
    "sentences. A chart or table holds only figures from the request or the passages, never made "
    "up ones."
)


def _slides(writer, prompt, options, material):
    count = options.get("count") or 8
    writer.step("Planning the slides")
    outline = writer.data(
        ask(
            "You plan presentations. Choose a layout for each slide: title for the first one, "
            "content for points, two for a comparison, chart or table only when the request or "
            "the passages give the figures, section between large parts, quote for a quotation "
            "from a passage.",
            material,
            prompt,
            end=f"Plan {count} slides that follow one line of thought.",
        ),
        shape(
            title=TEXT,
            slides=rows(
                shape(title=TEXT, layout=choice(*_PLACES), about=TEXT), least=count, most=count
            ),
        ),
    )
    planned = outline["slides"][:count]
    plan = "\n".join(f"{n}. {s['title']}: {s['about']}" for n, s in enumerate(planned, 1))
    made = []
    for number, about in enumerate(planned, 1):
        writer.step(f"Writing slide {number} of {len(planned)}")
        layout = "title" if number == 1 else about["layout"]
        end = (
            f"The presentation “{outline['title']}” has these slides:\n{plan}\n\n"
            f"Write slide {number}, “{about['title']}”: {about['about']}"
        )
        made.append(slide(writer, ask(SLIDE_RULES, material, prompt, end=end), layout, material))
    return outline["title"], {"theme": slides.theme(options.get("theme") or ""), "slides": made}


def slide(writer, messages, layout: str, material) -> dict:
    fields = dict(_PLACES[layout if layout in _PLACES else "content"]) | {"notes": TEXT}
    if material.passages:
        fields["source"] = WHOLE
    draft = writer.data(messages, shape(**fields)) | {"layout": layout}
    # Pictures are for people to add: the model cannot make any.
    if material.passages and layout not in {"title", "section"}:
        said = " ".join([str(draft.get("title") or ""), *map(str, draft.get("body") or [])])
        found = material.source(said, draft.get("source"))
        if found and not found["is_weak"]:
            page = f", page {found['page']}" if found["page"] else ""
            draft["notes"] = f"{draft['notes']}\n\nSource: {found['title']}{page}"
    return slides.build(draft)


# --- spreadsheets


_CELL = {"type": ["string", "number", "null"]}


def _sheet(writer, prompt, options, material):
    writer.step("Filling the spreadsheet")
    found = writer.data(
        ask(
            "You make spreadsheets. The first row holds the names of the columns. Write figures "
            "as numbers, without units or thousands separators, and dates as YYYY-MM-DD. For "
            "everything that can be computed write an Excel formula, such as =SUM(B2:B9), with "
            "the right cells.",
            material,
            prompt,
        ),
        shape(
            title=TEXT,
            sheets=rows(
                shape(name=TEXT, rows=rows(rows(_CELL, most=12), least=2, most=60)), most=4
            ),
        ),
    )
    return found["title"], parts.workbook(found["sheets"])


# --- whiteboards


DIAGRAMS = {
    "flowchart": "a flowchart of the steps and decisions",
    "mindmap": "a mind map: one central idea, its main branches, and their details",
    "architecture": "an architecture diagram of the components and what flows between them",
    "process": "a process diagram: who does what, in which order",
    "organization": "an organization chart",
}
_DIAGRAM = shape(
    title=TEXT,
    nodes=rows(
        shape(
            id=TEXT,
            label=TEXT,
            shape=choice("box", "round", "decision", "ellipse", "note"),
            group=TEXT,
        ),
        least=2,
        most=40,
    ),
    links=rows(shape(source=TEXT, target=TEXT, label=TEXT), most=60),
)


def _whiteboard(writer, prompt, options, material):
    title, graph = diagram(writer, prompt, options.get("diagram") or "flowchart", material)
    return title, {"elements": [], "files": {}, "diagram": graph}


def diagram(writer, prompt, style: str, material) -> tuple[str, dict]:
    style = style if style in DIAGRAMS else "flowchart"
    writer.step("Drawing the diagram")
    found = writer.data(
        ask(
            f"You design {DIAGRAMS[style]}. Give nodes with short labels of one to six words, and "
            "links between their ids. Leave the group empty unless several nodes belong together, "
            "such as those of one department or one system. Leave the label of a link empty unless "
            "it says something, such as yes or no.",
            material,
            prompt,
        ),
        _DIAGRAM,
    )
    return found["title"], checked_graph(found, style)


def checked_graph(found: dict, style: str) -> dict:
    nodes = {}
    for node in found["nodes"]:
        if label := str(node.get("label") or "").strip():
            nodes.setdefault(
                str(node.get("id")),
                {
                    "id": str(node.get("id")),
                    "label": label[:120],
                    "shape": node.get("shape") or "box",
                    "group": str(node.get("group") or "").strip()[:60],
                },
            )
    links = [
        {
            "source": str(link["source"]),
            "target": str(link["target"]),
            "label": str(link.get("label") or "")[:60],
        }
        for link in found["links"]
        if str(link.get("source")) in nodes
        and str(link.get("target")) in nodes
        and link["source"] != link["target"]
    ]
    if len(nodes) < 2:
        raise InferenceError(UNUSABLE)
    return {"style": style, "nodes": list(nodes.values()), "links": links}


# --- dashboards


def _dashboard(writer, prompt, options, material):
    if given := options.get("table"):  # From a spreadsheet, exactly as it is there.
        data = parts.data_table(given["name"], given["columns"], given["rows"])
    else:
        writer.step("Collecting the figures")
        found = writer.data(
            ask(
                "You put figures into one table. Take them only from the request or the passages. "
                "Write numbers without units, and put the unit in the name of the column.",
                material,
                prompt,
            ),
            shape(
                name=TEXT,
                columns=rows(TEXT, least=2, most=10),
                rows=rows(rows(_CELL, least=2, most=10), least=1, most=80),
            ),
        )
        data = parts.data_table(found["name"], unique(map(str, found["columns"])), found["rows"])
    title, widgets, filters = widgets_for(writer, prompt, data)
    return title, {"data": [data], "widgets": widgets, "filters": filters}


def widgets_for(writer, prompt, data, *, most: int = 8):
    writer.step("Choosing the charts")
    names = [column["name"] for column in data["columns"]]
    numbers = [column["name"] for column in data["columns"] if column["type"] == "number"]
    about = summary(names, data["rows"])
    system = (
        "You design dashboards for a table. Begin with two to four figures (stat), then charts, "
        "then one table. A chart has a column for its groups and a column of numbers with a "
        "measure: sum, average, count, min or max. Use line for time, bar or horizontal for "
        "comparisons, and doughnut only for few parts of a whole. Give each widget a title that "
        "says what it shows. A filter is a text column with few different values."
    )
    column, value = choice(*names), choice(*(numbers or names))
    found = writer.data(
        [
            {"role": "system", "content": f"{_WHO} {system}"},
            {"role": "user", "content": f"{about}\n\nRequest: {prompt}"},
        ],
        shape(
            title=TEXT,
            widgets=rows(
                shape(
                    type=choice("stat", "chart", "table"),
                    title=TEXT,
                    chart=choice(*slides.CHART_TYPES),
                    group=column,
                    value=value,
                    measure=choice(*parts.MEASURES),
                ),
                least=1,
                most=most,
            ),
            filters={"type": "array", "items": column, "maxItems": 3},
        ),
    )
    widgets = [parts.widget(w, data) for w in found["widgets"]]
    filters = [f for f in dict.fromkeys(found["filters"]) if f in names]
    return found["title"], widgets, [{"data": data["id"], "column": f} for f in filters]


# --- apps


APP_RULES = (
    "You write small web apps as one complete HTML file with the CSS and JavaScript inside it. "
    "The app runs in a closed frame: it cannot load anything, reach a server, open windows, use "
    "cookies or storage. There is a global Chart from Chart.js 4 for charts. Use plain "
    "JavaScript, a clean and modern look that also works in a narrow window, labels for every "
    "field, and messages for wrong input. Everything that is shown has to work. Use no example "
    "figures, unless the user asks for them. Give only the HTML."
)


def _app(writer, prompt, options, material):
    writer.step("Writing the app")
    html = html_of(writer.text(ask(APP_RULES, material, prompt)))
    found = re.search(r"<title>([^<]+)</title>", html, re.IGNORECASE)
    return found and found.group(1), {"html": html}


def html_of(text: str) -> str:
    fenced = re.search(r"```(?:html)?\s*\n(.*?)```", text, re.DOTALL)
    html = (fenced.group(1) if fenced else text).strip()
    begin = re.search(r"<!doctype html|<html|<body|<div|<style", html, re.IGNORECASE)
    if begin is None:
        raise InferenceError(UNUSABLE)
    return html[begin.start() :]


# --- learning


def _cards(writer, prompt, options, material):
    title, cards = cards_for(writer, prompt, options.get("count") or 15, material)
    return title, {"cards": cards}


def cards_for(writer, prompt, count: int, material, known: list[str] = ()):
    fields = {"front": TEXT, "back": TEXT}
    if material.passages:
        fields["source"] = WHOLE
    system = (
        "You make flashcards for learning. The front asks one thing: a question or a term. The "
        "back answers it in one or two sentences. Each card covers something else that matters."
    )
    if material.passages:
        system += " The source is the number of the passage that a card comes from."
    title, cards = "", []
    for size in _batches(count, 10):
        writer.step(f"Writing card {len(cards) + 1} of {count}")
        found = writer.data(
            ask(system, material, prompt, end=_more(size, "cards", [*known, *_fronts(cards)])),
            shape(title=TEXT, cards=rows(shape(**fields), most=size)),
        )
        title = title or found["title"]
        for card in found["cards"]:
            front, back = str(card["front"]).strip(), str(card["back"]).strip()
            if front and back and front.lower() not in {f.lower() for f in _fronts(cards)}:
                made = {"id": new_id(), "front": front, "back": back}
                cards.append(made | _with_source(material, f"{front} {back}", card))
    return title, _some(cards)


def _fronts(cards) -> list[str]:
    return [card["front"] for card in cards]


def _quiz(writer, prompt, options, material):
    count, level = options.get("count") or 10, options.get("difficulty") or ""
    title, questions = questions_for(writer, prompt, count, level, material)
    return title, {"questions": questions}


def questions_for(writer, prompt, count: int, level: str, material, known: list[str] = ()):
    fields = {
        "text": TEXT,
        "right": TEXT,
        "wrong": rows(TEXT, least=3, most=3),
        "explanation": TEXT,
        "difficulty": choice(level) if level in DIFFICULTIES else choice(*DIFFICULTIES),
    }
    if material.passages:
        fields["source"] = WHOLE
    system = (
        "You write multiple choice questions. Each has one right answer and three wrong ones that "
        "sound possible, are of similar length and are clearly wrong for someone who knows the "
        "subject. The explanation says why the right answer is right. Never write “all of the "
        "above”."
    )
    if material.passages:
        system += " The source is the number of the passage that a question comes from."
    title, questions = "", []
    for size in _batches(count, 5):
        writer.step(f"Writing question {len(questions) + 1} of {count}")
        texts = [question["text"] for question in questions]
        found = writer.data(
            ask(system, material, prompt, end=_more(size, "questions", [*known, *texts])),
            shape(title=TEXT, questions=rows(shape(**fields), most=size)),
        )
        title = title or found["title"]
        for row in found["questions"]:
            if made := _checked_question(row, material):
                if made["text"] not in [q["text"] for q in questions]:
                    questions.append(made)
    return title, _some(questions)


def _checked_question(row, material) -> dict | None:
    text, right = str(row["text"]).strip(), str(row["right"]).strip()
    options = list(dict.fromkeys(str(w).strip() for w in row["wrong"] if str(w).strip()))
    options = [option for option in options if option.lower() != right.lower()]
    if not text or not right or not options:
        return None
    options.append(right)
    # Models put the right answer in the same place again and again.
    random.shuffle(options)
    made = {
        "id": new_id(),
        "text": text,
        "options": options,
        "answer": options.index(right),
        "explanation": str(row["explanation"]).strip(),
        "difficulty": row["difficulty"],
    }
    return made | _with_source(material, f"{text} {right} {row['explanation']}", row)


def _batches(count: int, size: int) -> list[int]:
    return [min(size, count - done) for done in range(0, count, size)]


def _more(size: int, what: str, known: list[str]) -> str:
    text = f"Write {size} {what}."
    if known:
        text += " These exist already, so write about other things:\n"
        text += "\n".join(f"- {one[:150]}" for one in known[-40:])
    return text


def _with_source(material, text: str, row: dict) -> dict:
    found = material.source(text, row.get("source"))
    return {"source": found} if found else {}


def _some(rows: list) -> list:
    if not rows:
        raise InferenceError(UNUSABLE)
    return rows
