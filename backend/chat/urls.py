from django.urls import path

from . import views

urlpatterns = [
    path("conversations", views.ConversationListView.as_view()),
    path("conversations/<uuid:pk>", views.ConversationDetailView.as_view()),
    path("conversations/<uuid:pk>/messages", views.MessageListView.as_view()),
    path("conversations/<uuid:pk>/export", views.ExportView.as_view()),
    path("messages/<uuid:pk>/regenerate", views.RegenerateView.as_view()),
    path("messages/<uuid:pk>/stop", views.StopView.as_view()),
]
