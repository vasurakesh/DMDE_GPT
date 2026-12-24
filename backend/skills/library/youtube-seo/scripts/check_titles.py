"""Check titles for a video, one on each line of the input."""

import re
import sys

MOST = 60
WORN = {"ultimate", "amazing", "insane", "shocking", "unbelievable", "epic"}


def problems(title):
    if len(title) > MOST:
        yield f"{len(title) - MOST} characters too long, ends as “{title[:MOST].rstrip()}…”"
    if len(title) < 20:
        yield "very short, says little about the video"
    loud = [word for word in re.findall(r"[^\W\d_]{4,}", title) if word.isupper()]
    if len(loud) > 1:
        yield "more than one word in capitals"
    if len(re.findall(r"[!?]", title)) > 1:
        yield "more than one exclamation or question mark"
    if worn := WORN & set(title.lower().split()):
        yield f"worn out: {', '.join(sorted(worn))}"


titles = [line.strip(" -*") for line in sys.stdin if line.strip()]
for title in titles:
    found = list(problems(title))
    print(f"{'CHANGE' if found else 'OK':6} {len(title):3} {title}")
    for text in found:
        print(f"           {text}")
if not titles:
    print("Give the titles as input, one on each line.")
