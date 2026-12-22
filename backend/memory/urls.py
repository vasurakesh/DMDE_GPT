from django.urls import path

from . import views

urlpatterns = [
    path("memories", views.MemoryListView.as_view()),
    path("memories/<uuid:pk>", views.MemoryDetailView.as_view()),
    path("notes", views.NoteListView.as_view()),
    path("notes/<uuid:pk>", views.NoteDetailView.as_view()),
]
