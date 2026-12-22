#!/usr/bin/env python3
"""Ask an installed server a fixed set of questions about known documents, and count what it finds.

Run it before and after changing a search setting or a model, and compare the figures:

    DMDEGPT_PASSWORD=... evaluation/evaluate.py --url https://dmdegpt.example.lan \\
        --ca /opt/dmdegpt-0.2.0/certs/ca.crt --user yourname [--answers]

It needs only Python, and the permission to upload. It makes a library called "Evaluation" for that
person and keeps it for the next run. With --answers it has the default model answer every question
instead, which takes much longer.
"""

import argparse
import getpass
import http.cookiejar
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).parent
FILES = (
    "employee-handbook.docx",
    "travel-policy.pdf",
    "security-standard.pdf",
    "lease-v1.pdf",
    "safety-memo-scanned.pdf",
    "site-overview.xlsx",
    "release-notes.md",
    "supplier-notice.pdf",
)


class Server:
    def __init__(self, url: str, ca: str | None):
        self.url = url.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=ca)),
            urllib.request.HTTPCookieProcessor(self.cookies),
        )

    def _send(self, method: str, path: str, body: bytes | None, content_type: str):
        token = next((c.value for c in self.cookies if c.name == "csrftoken"), "")
        headers = {"Content-Type": content_type, "X-CSRFToken": token, "Referer": self.url + "/"}
        request = urllib.request.Request(f"{self.url}/api/{path}", body, headers, method=method)
        try:
            with self.opener.open(request, timeout=120) as response:
                return json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            sys.exit(f"{method} {path}: {error.code} {error.read().decode(errors='replace')[:300]}")

    def get(self, path: str):
        return self._send("GET", path, None, "application/json")

    def post(self, path: str, data: dict):
        return self._send("POST", path, json.dumps(data).encode(), "application/json")

    def upload(self, path: str, file: Path):
        mark = uuid.uuid4().hex
        head = f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="{file.name}"\r\n\r\n'
        body = head.encode() + file.read_bytes() + f"\r\n--{mark}--\r\n".encode()
        return self._send("POST", path, body, f"multipart/form-data; boundary={mark}")


def prepare(server: Server) -> tuple[str, dict[str, str]]:
    """The library's id, and the name of the file behind each document."""
    libraries = server.get("knowledge/libraries")
    library = next((x for x in libraries if x["name"] == "Evaluation" and x["level"] == "manage"), None)
    library = library or server.post("knowledge/libraries", {"name": "Evaluation"})
    path = f"knowledge/libraries/{library['id']}/documents"
    present = {d["latest"]["file_name"] for d in server.get(path)["results"]}
    for name in FILES:
        if name not in present:
            server.upload(path, HERE / "documents" / name)
    print("Waiting for the documents to be processed ...", file=sys.stderr)
    while True:
        documents = server.get(path)["results"]
        failed = [d["title"] for d in documents if d["latest"]["status"] == "failed"]
        if failed:
            sys.exit(f"Processing failed for: {', '.join(failed)}")
        if all(d["latest"]["status"] == "ready" for d in documents):
            return library["id"], {d["id"]: Path(d["latest"]["file_name"]).stem for d in documents}
        time.sleep(2)


def is_right(question: dict, name: str, page: int | None) -> bool:
    return name == question["document"] and question.get("page") in (None, page)


def share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.0f}%)" if whole else "none"


def evaluate_search(server: Server, library: str, names: dict, questions: list[dict]) -> None:
    ranks, wrong_hits, seconds = [], 0, []
    for question in questions:
        started = time.monotonic()
        hits = server.post("knowledge/search", {"query": question["question"], "libraries": [library]})
        seconds.append(time.monotonic() - started)
        if not question["document"]:
            wrong_hits += bool(hits)
            continue
        places = [(names[h["chunk"]["document"]], h["chunk"]["page"]) for h in hits]
        rank = next((i for i, p in enumerate(places, 1) if is_right(question, *p)), None)
        ranks.append(rank)
        if rank != 1:
            print(f"  {question['question']}  right place: {rank or 'not found'}  first: {places[:1]}")
    unanswerable = len(questions) - len(ranks)
    print("Search")
    print(f"  Right place first:             {share(ranks.count(1), len(ranks))}")
    print(f"  Right place in the first five: {share(sum(r is not None and r <= 5 for r in ranks), len(ranks))}")
    print(f"  Mean reciprocal rank:          {sum(1 / r for r in ranks if r) / len(ranks):.2f}")
    print(f"  Results although there is no answer: {share(wrong_hits, unanswerable)}")
    print(f"  Seconds for one search:        {sorted(seconds)[len(seconds) // 2]:.1f} (median)")


def answer(server: Server, library: str, question: str) -> dict:
    chat = server.post("conversations", {"is_temporary": True})["id"]
    ask = {"content": question, "sources": {"libraries": [library], "documents": []}, "reasoning_level": "fast"}
    server.post(f"conversations/{chat}/messages", ask)
    while True:
        message = server.get(f"conversations/{chat}/messages")[-1]
        if message["status"] not in ("pending", "streaming"):
            return message
        time.sleep(1)


def evaluate_answers(server: Server, library: str, names: dict, questions: list[dict]) -> None:
    cited = facts = complete = honest = 0
    right = total = 0
    answerable = [q for q in questions if q["document"]]
    for question in questions:
        message = answer(server, library, question["question"])
        complete += message["status"] == "complete"
        places = [(names[c["document"]], c["page"]) for c in message["citations"] if not c["is_weak"]]
        if not question["document"]:
            honest += message["grounding"] == "not_found" or not places
            continue
        good = sum(is_right(question, *p) for p in places)
        right, total, cited = right + good, total + len(places), cited + bool(good)
        found = any(a.lower() in message["content"].lower() for a in question["answer"])
        facts += found
        if not (good and found):
            text = " ".join(message["content"].split())
            print(f"  {question['question']}  fact: {found}  cited: {places}  answer: {text[:160]}")
    print("Answers")
    print(f"  Finished:                      {share(complete, len(questions))}")
    print(f"  Contain the expected fact:     {share(facts, len(answerable))}")
    print(f"  Cite the expected place:       {share(cited, len(answerable))}")
    print(f"  Citations to the expected place: {share(right, total)}")
    print(f"  No source when there is no answer: {share(honest, len(questions) - len(answerable))}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--url", default="https://localhost")
    parser.add_argument("--ca", help="the server's certificate authority, certs/ca.crt")
    parser.add_argument("--user", required=True)
    parser.add_argument("--answers", action="store_true", help="measure the model's answers, not the search")
    options = parser.parse_args()
    server = Server(options.url, options.ca)
    server.get("auth/session")
    password = os.environ.get("DMDEGPT_PASSWORD") or getpass.getpass()
    server.post("auth/login", {"username": options.user, "password": password})
    questions = json.loads((HERE / "questions.json").read_text())
    library, names = prepare(server)
    measure = evaluate_answers if options.answers else evaluate_search
    measure(server, library, names, questions)


if __name__ == "__main__":
    main()
