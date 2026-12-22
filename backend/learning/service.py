"""A person's own progress. Whoever can open a deck or a quiz can learn with it."""

from collections import Counter
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from artifacts.models import Artifact

from . import schedule
from .models import CardProgress, CardReview, QuizAttempt

Kind = Artifact.Kind
MOST_SETS = 200
SCHEDULE_DAYS = 14
KNOWN_DAYS = 21  # Cards that need to be seen less often than this count as known.


def cards_of(artifact) -> set[str]:
    return {card["id"] for card in artifact.content["cards"]}


@transaction.atomic
def review(user, artifact, card: str, grade: str) -> CardProgress:
    if card not in cards_of(artifact):
        raise ValidationError({"card": ["This card no longer exists."]})
    now = timezone.now()
    CardProgress.objects.get_or_create(
        user=user, artifact=artifact, card=card, defaults={"due_at": now}
    )
    progress = CardProgress.objects.select_for_update().get(user=user, artifact=artifact, card=card)
    schedule.grade(progress, grade, now)
    progress.save()
    CardReview.objects.create(user=user, artifact=artifact, card=card, grade=grade, reviewed_at=now)
    return progress


def attempt(user, artifact, answers: list[dict]) -> QuizAttempt:
    """Graded here, against the quiz as it is now."""
    questions = {question["id"]: question for question in artifact.content["questions"]}
    rows, seen = [], set()
    for given in answers:
        question = questions.get(given["question"])
        if question is None or given["question"] in seen:
            raise ValidationError({"answers": ["The quiz was changed. Start it again."]})
        seen.add(given["question"])
        choice = given["choice"]
        if choice is not None and not 0 <= choice < len(question["options"]):
            raise ValidationError({"answers": ["The quiz was changed. Start it again."]})
        rows.append(
            {
                "question": question["id"],
                "text": question["text"],
                "choice": choice,
                "answer": question["answer"],
                "is_right": choice == question["answer"],
                "difficulty": question["difficulty"],
            }
        )
    right = sum(row["is_right"] for row in rows)
    return QuizAttempt.objects.create(
        user=user, artifact=artifact, answers=rows, right=right, total=len(rows)
    )


def overview(user, offset_minutes: int) -> dict:
    """`offset_minutes` is the person's distance from UTC, because a day is theirs."""
    now, shift = timezone.now(), timedelta(minutes=offset_minutes)
    today = (now + shift).date()
    visible = Artifact.objects.visible_to(user).select_related("project")
    decks = list(visible.filter(kind=Kind.CARDS)[:MOST_SETS])
    quizzes = list(visible.filter(kind=Kind.QUIZ)[:MOST_SETS])
    progress: dict = {}
    for row in CardProgress.objects.filter(user=user, artifact__in=decks):
        progress.setdefault(row.artifact_id, {})[row.card] = row
    upcoming: Counter = Counter()
    deck_rows = []
    for deck in decks:
        known = progress.get(deck.pk, {})
        mine = [known[card] for card in cards_of(deck) if card in known]
        for row in mine:
            upcoming[max(today, (row.due_at + shift).date())] += 1
        deck_rows.append(
            _about(deck)
            | {
                "cards": len(deck.content["cards"]),
                "due": sum(row.due_at <= now for row in mine),
                "new": len(deck.content["cards"]) - len(mine),
                "known": sum(row.interval_days >= KNOWN_DAYS for row in mine),
            }
        )
    reviewed = CardReview.objects.filter(user=user, reviewed_at__gte=now - timedelta(days=400))
    times = list(reviewed.values_list("reviewed_at", flat=True))
    attempts = QuizAttempt.objects.filter(user=user)
    times += attempts.filter(created_at__gte=now - timedelta(days=400)).values_list(
        "created_at", flat=True
    )
    days = Counter((time + shift).date() for time in times)
    return {
        "due": sum(row["due"] for row in deck_rows),
        "done_today": days[today],
        "streak": _streak(days, today),
        "schedule": [
            {"date": day, "cards": upcoming[day]}
            for day in (today + timedelta(days=n) for n in range(SCHEDULE_DAYS))
        ],
        "decks": deck_rows,
        "quizzes": _quizzes(quizzes, attempts),
    }


def _about(artifact) -> dict:
    project = artifact.project
    return {
        "id": artifact.pk,
        "title": artifact.title,
        "project_name": project.name if project else None,
    }


def _streak(days: Counter, today) -> int:
    """Days in a row. A day that has only begun does not break it."""
    day, count = today if days[today] else today - timedelta(days=1), 0
    while days[day]:
        day, count = day - timedelta(days=1), count + 1
    return count


def _quizzes(quizzes, attempts) -> list[dict]:
    counts = {
        row["artifact"]: row
        for row in attempts.filter(artifact__in=quizzes)
        .values("artifact")
        .annotate(count=Count("id"), last=Max("created_at"))
        .order_by()
    }
    best: dict = {}
    for row in attempts.filter(artifact__in=quizzes).only("artifact_id", "right", "total"):
        share = round(100 * row.right / row.total) if row.total else 0
        best[row.artifact_id] = max(best.get(row.artifact_id, 0), share)
    return [
        _about(quiz)
        | {
            "questions": len(quiz.content["questions"]),
            "attempts": counts.get(quiz.pk, {}).get("count", 0),
            "last_at": counts.get(quiz.pk, {}).get("last"),
            "best_percent": best.get(quiz.pk),
        }
        for quiz in quizzes
    ]
