"""Spaced repetition: a card comes back later each time that a person knew it.

This is the SM-2 method with the usual four buttons. An interval grows by the ease of the card,
and the ease follows how hard the card was.
"""

from datetime import datetime, timedelta

from .models import CardProgress, CardReview

Grade = CardReview.Grade
AGAIN_MINUTES = 10
MIN_EASE = 1.3
MAX_DAYS = 365
_FIRST_DAYS = {Grade.HARD: 1, Grade.GOOD: 1, Grade.EASY: 4}
_SECOND_DAYS = {Grade.HARD: 2, Grade.GOOD: 4, Grade.EASY: 8}
_EASE = {Grade.AGAIN: -0.2, Grade.HARD: -0.15, Grade.GOOD: 0, Grade.EASY: 0.15}


def grade(progress: CardProgress, given: str, now: datetime):
    progress.ease = max(MIN_EASE, progress.ease + _EASE[given])
    if given == Grade.AGAIN:
        if progress.repetitions:
            progress.lapses += 1
        progress.repetitions = 0
        progress.interval_days = 0
        progress.due_at = now + timedelta(minutes=AGAIN_MINUTES)
        return
    if progress.repetitions == 0:
        days = _FIRST_DAYS[given]
    elif progress.repetitions == 1:
        days = _SECOND_DAYS[given]
    else:
        growth = {Grade.HARD: 1.2, Grade.GOOD: progress.ease, Grade.EASY: progress.ease * 1.3}
        days = max(progress.interval_days + 1, progress.interval_days * growth[given])
    progress.repetitions += 1
    progress.interval_days = min(MAX_DAYS, days)
    progress.due_at = now + timedelta(days=progress.interval_days)
