from rest_framework import serializers

from .models import CardProgress, CardReview, QuizAttempt


class CardProgressSerializer(serializers.ModelSerializer):
    class Meta:
        model = CardProgress
        fields = ["card", "due_at", "interval_days", "repetitions", "lapses"]
        read_only_fields = fields


class ReviewSerializer(serializers.Serializer):
    card = serializers.CharField(max_length=40)
    grade = serializers.ChoiceField(choices=CardReview.Grade.choices)


class AnswerSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=40)
    choice = serializers.IntegerField(allow_null=True, help_text="Null when it was left out.")


class NewAttemptSerializer(serializers.Serializer):
    answers = AnswerSerializer(many=True, allow_empty=False, max_length=500)


class GradedAnswerSerializer(serializers.Serializer):
    question = serializers.CharField()
    text = serializers.CharField()
    choice = serializers.IntegerField(allow_null=True)
    answer = serializers.IntegerField()
    is_right = serializers.BooleanField()
    difficulty = serializers.CharField()


class AttemptSerializer(serializers.ModelSerializer):
    answers = GradedAnswerSerializer(many=True, read_only=True)

    class Meta:
        model = QuizAttempt
        fields = ["id", "right", "total", "answers", "created_at"]
        read_only_fields = fields


class _SetSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    project_name = serializers.CharField(allow_null=True)


class DeckSerializer(_SetSerializer):
    cards = serializers.IntegerField()
    due = serializers.IntegerField()
    new = serializers.IntegerField()
    known = serializers.IntegerField()


class QuizSerializer(_SetSerializer):
    questions = serializers.IntegerField()
    attempts = serializers.IntegerField()
    last_at = serializers.DateTimeField(allow_null=True)
    best_percent = serializers.IntegerField(allow_null=True)


class ScheduleDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    cards = serializers.IntegerField()


class LearningOverviewSerializer(serializers.Serializer):
    due = serializers.IntegerField()
    done_today = serializers.IntegerField()
    streak = serializers.IntegerField(help_text="Days in a row.")
    schedule = ScheduleDaySerializer(many=True)
    decks = DeckSerializer(many=True)
    quizzes = QuizSerializer(many=True)
