"""Recommend a reasoning level from the wording of a request."""

import re

from models_registry.models import ReasoningLevel

_DEEP = re.compile(
    r"\b(analy[sz]e|compare|evaluate|prove|derive|debug|refactor|architect(ure)?|design|"
    r"optimi[sz]e|trade-?offs?|root cause|strategy|step by step|critique|investigate)\b",
    re.IGNORECASE,
)
_MAXIMUM = re.compile(
    r"\b(comprehensive|in[- ]depth|exhaustive|end[- ]to[- ]end|rigorous|"
    r"detailed (plan|design|analysis))\b",
    re.IGNORECASE,
)


def recommend_level(text: str) -> str:
    """Score length, wording, code and the number of separate questions or list items."""
    words = len(text.split())
    parts = text.count("?") + len(re.findall(r"^\s*(?:[-*]|\d+[.)])\s", text, re.MULTILINE))
    score = (words > 25) + (words > 150) + (words > 600)
    score += min(2, len(_DEEP.findall(text)))
    score += 2 * bool(_MAXIMUM.search(text))
    score += "```" in text
    score += parts >= 3
    if score == 0:
        return ReasoningLevel.FAST
    if score == 1:
        return ReasoningLevel.BALANCED
    return ReasoningLevel.DEEP if score < 5 else ReasoningLevel.MAXIMUM
