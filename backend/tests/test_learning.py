"""Flashcards that come back at the right time, and quizzes with results."""

from datetime import timedelta

import pytest
from django.utils import timezone

from learning import schedule
from learning.models import CardProgress, CardReview, QuizAttempt

from .test_artifacts import made
from .test_knowledge import ana, ben, commit, grant
from .test_projects import join, make_project

__all__ = ["ana", "ben", "commit", "join", "made", "make_project"]
CARDS = {"cards": [{"id": n, "front": n, "back": n} for n in "abc"]}
QUIZ = {
    "questions": [
        {"id": n, "text": n, "options": ["x", "y"], "answer": 1, "difficulty": "easy"} for n in "ab"
    ]
}


def test_intervals_grow_until_a_card_is_forgotten():
    now, card = timezone.now(), CardProgress()
    days = []
    for grade in ("good", "good", "good", "good", "again", "good"):
        schedule.grade(card, grade, now)
        days.append(round((card.due_at - now) / timedelta(days=1), 2))
    assert days == [1, 4, 10, 25, 0.01, 1]
    assert (card.lapses, card.ease) == (1, 2.3)


@pytest.mark.parametrize("grade", ["again", "hard"])
def test_the_ease_has_a_floor(grade):
    card = CardProgress()
    for _ in range(20):
        schedule.grade(card, grade, timezone.now())
    assert card.ease == schedule.MIN_EASE


def test_an_interval_ends_at_a_year():
    card = CardProgress()
    for _ in range(20):
        schedule.grade(card, "easy", timezone.now())
    assert card.interval_days == schedule.MAX_DAYS


def test_progress_is_personal(ana, ben, client_for, made, make_project, join):
    project = make_project(ana)
    join(ana, project, grant("user", "view", user=ben))
    deck = made(ana, "cards", content=CARDS, project=project)["id"]
    url = f"/api/learning/decks/{deck}/reviews"
    assert client_for(ben).post(url, {"card": "a", "grade": "good"}).json()["repetitions"] == 1
    assert client_for(ben).post(url, {"card": "b", "grade": "again"}).status_code == 200
    assert client_for(ben).post(url, {"card": "gone", "grade": "good"}).status_code == 400
    assert {row["card"] for row in client_for(ben).get(url).json()} == {"a", "b"}
    assert client_for(ana).get(url).json() == []
    CardProgress.objects.filter(card="b").update(due_at=timezone.now())
    seen = client_for(ben).get("/api/learning/overview?offset=330").json()
    (row,) = seen["decks"]
    assert (row["cards"], row["due"], row["new"], row["known"]) == (3, 1, 1, 0)
    assert (seen["due"], seen["done_today"], seen["streak"]) == (1, 2, 1)
    assert [day["cards"] for day in seen["schedule"][:3]] == [1, 1, 0]
    assert client_for(ana).get("/api/learning/overview").json()["streak"] == 0


def test_a_streak_survives_until_the_day_is_over(ana, client_for, made):
    deck = made(ana, "cards", content=CARDS)["id"]
    for days in (1, 2, 4):
        when = timezone.now() - timedelta(days=days)
        CardReview.objects.create(
            user=ana, artifact_id=deck, card="a", grade="good", reviewed_at=when
        )
    assert client_for(ana).get("/api/learning/overview").json()["streak"] == 2


def test_a_quiz_is_graded_on_the_server(ana, client_for, made):
    client, quiz = client_for(ana), made(ana, "quiz", content=QUIZ)["id"]
    url = f"/api/learning/quizzes/{quiz}/attempts"
    answers = [{"question": "a", "choice": 1}, {"question": "b", "choice": None}]
    result = client.post(url, {"answers": answers}, format="json").json()
    assert (result["right"], result["total"]) == (1, 2)
    assert [a["is_right"] for a in result["answers"]] == [True, False]
    for wrong in (
        [{"question": "z", "choice": 0}],
        [{"question": "a", "choice": 2}],
        [{"question": "a", "choice": 1}] * 2,
        [],
    ):
        assert client.post(url, {"answers": wrong}, format="json").status_code == 400
    assert len(client.get(url).json()) == QuizAttempt.objects.count() == 1
    row = client.get("/api/learning/overview").json()["quizzes"][0]
    assert (row["questions"], row["attempts"], row["best_percent"]) == (2, 1, 50)
