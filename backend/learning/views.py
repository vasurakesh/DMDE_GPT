from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from artifacts.models import Artifact

from . import service
from .models import CardProgress, QuizAttempt
from .serializers import (
    AttemptSerializer,
    CardProgressSerializer,
    LearningOverviewSerializer,
    NewAttemptSerializer,
    ReviewSerializer,
)

_READ = ["artifacts.read"]
_MOST_ATTEMPTS = 50


def _set(request, pk, kind) -> Artifact:
    return get_object_or_404(Artifact.objects.visible_to(request.user), pk=pk, kind=kind)


class OverviewView(APIView):
    """What is due, and how it is going."""

    required_permissions = {"GET": _READ}

    @extend_schema(
        parameters=[OpenApiParameter("offset", int, description="Minutes ahead of UTC.")],
        responses=LearningOverviewSerializer,
    )
    def get(self, request):
        try:
            offset = max(-840, min(840, int(request.query_params.get("offset", 0))))
        except ValueError:
            offset = 0
        return Response(LearningOverviewSerializer(service.overview(request.user, offset)).data)


class DeckProgressView(generics.ListAPIView):
    required_permissions = {"GET": _READ, "POST": _READ}
    serializer_class = CardProgressSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return CardProgress.objects.none()
        deck = _set(self.request, self.kwargs["pk"], Artifact.Kind.CARDS)
        return CardProgress.objects.filter(
            user=self.request.user, artifact=deck, card__in=service.cards_of(deck)
        )

    @extend_schema(request=ReviewSerializer, responses=CardProgressSerializer)
    def post(self, request, pk):
        deck = _set(request, pk, Artifact.Kind.CARDS)
        form = ReviewSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        progress = service.review(request.user, deck, **form.validated_data)
        return Response(CardProgressSerializer(progress).data)


class AttemptListView(generics.ListAPIView):
    required_permissions = {"GET": _READ, "POST": _READ}
    serializer_class = AttemptSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return QuizAttempt.objects.none()
        quiz = _set(self.request, self.kwargs["pk"], Artifact.Kind.QUIZ)
        return QuizAttempt.objects.filter(user=self.request.user, artifact=quiz)[:_MOST_ATTEMPTS]

    @extend_schema(request=NewAttemptSerializer, responses={201: AttemptSerializer})
    def post(self, request, pk):
        quiz = _set(request, pk, Artifact.Kind.QUIZ)
        form = NewAttemptSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        made = service.attempt(request.user, quiz, form.validated_data["answers"])
        return Response(AttemptSerializer(made).data, status=status.HTTP_201_CREATED)
