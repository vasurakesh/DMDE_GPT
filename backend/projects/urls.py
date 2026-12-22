from django.urls import path

from . import views

urlpatterns = [
    path("projects", views.ProjectListView.as_view()),
    path("projects/<uuid:pk>", views.ProjectDetailView.as_view()),
    path("projects/<uuid:pk>/members", views.MembersView.as_view()),
    path("projects/<uuid:pk>/leave", views.LeaveView.as_view()),
    path("projects/<uuid:pk>/instructions", views.InstructionsView.as_view()),
    path("projects/<uuid:pk>/activity", views.ActivityView.as_view()),
    path("admin/projects", views.ProjectOwnersView.as_view()),
    path("admin/projects/<uuid:pk>", views.ProjectOwnerView.as_view()),
]
