"""What changed between two versions of a document, by comparing their text."""

from difflib import SequenceMatcher

from .ingest import load_parsed

MAX_BLOCKS = 5000


def compare_versions(old, new) -> list[dict]:
    """Added, removed and changed blocks in reading order, each with its page and headings."""
    before, after = _blocks(old), _blocks(new)
    matcher = SequenceMatcher(
        None, [b["text"] for b in before], [b["text"] for b in after], autojunk=False
    )
    changes = []
    for kind, a, b, c, d in matcher.get_opcodes():
        if kind == "equal":
            continue
        for left, right in _pair(before[a:b], after[c:d]):
            place = right or left
            changes.append(
                {
                    "kind": "changed" if left and right else "added" if right else "removed",
                    "heading_path": place["path"],
                    "old_text": left["text"] if left else "",
                    "new_text": right["text"] if right else "",
                    "old_page": left["page"] if left else None,
                    "new_page": right["page"] if right else None,
                }
            )
    return changes


def _blocks(version) -> list[dict]:
    path: list[tuple[int, str]] = []
    blocks = []
    for block in load_parsed(version)["blocks"][:MAX_BLOCKS]:
        text = " ".join(block["text"].split())
        if block["type"] == "heading":
            path = [p for p in path if p[0] < (block["level"] or 1)]
            path.append((block["level"] or 1, text))
        blocks.append({"text": text, "page": block["page"], "path": [t for _, t in path]})
    return blocks


def _pair(old: list[dict], new: list[dict]) -> list[tuple[dict | None, dict | None]]:
    """Match each old block with the first later new block that is still much like it."""
    pairs, at = [], 0
    for left in old:
        found = next(
            (i for i in range(at, len(new)) if _alike(left["text"], new[i]["text"])),
            None,
        )
        if found is None:
            pairs.append((left, None))
            continue
        pairs += [(None, right) for right in new[at:found]]
        pairs.append((left, new[found]))
        at = found + 1
    return pairs + [(None, right) for right in new[at:]]


def _alike(old: str, new: str) -> bool:
    matcher = SequenceMatcher(None, old.split(), new.split(), autojunk=False)
    return matcher.quick_ratio() > 0.5 and matcher.ratio() > 0.5
