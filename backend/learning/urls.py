from django.urls import path

from . import views

urlpatterns = [
    path("learning/overview", views.OverviewView.as_view()),
    path("learning/decks/<uuid:pk>/reviews", views.DeckProgressView.as_view()),
    path("learning/quizzes/<uuid:pk>/attempts", views.AttemptListView.as_view()),
]
