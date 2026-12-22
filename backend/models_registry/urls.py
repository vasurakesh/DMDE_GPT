from django.urls import path

from . import views

urlpatterns = [
    path("models", views.AvailableModelsView.as_view()),
    path("admin/providers", views.ProviderListView.as_view()),
    path("admin/providers/<uuid:pk>", views.ProviderDetailView.as_view()),
    path("admin/models", views.ModelListView.as_view()),
    path("admin/models/status", views.RegistryStatusView.as_view()),
    path("admin/models/<uuid:pk>", views.ModelDetailView.as_view()),
    path("admin/models/<uuid:pk>/default", views.ModelDefaultView.as_view()),
]
