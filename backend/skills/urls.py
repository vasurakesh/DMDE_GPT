from django.urls import path

from . import views

urlpatterns = [
    path("skills", views.SkillListView.as_view()),
    path("skills/import", views.SkillImportView.as_view()),
    path("skills/suggest", views.SkillSuggestView.as_view()),
    path("skills/<uuid:pk>", views.SkillDetailView.as_view()),
    path("skills/<uuid:pk>/submit", views.SkillSubmitView.as_view()),
    path("skills/<uuid:pk>/access", views.SkillAccessView.as_view()),
    path("skills/<uuid:pk>/projects/<uuid:project>", views.SkillProjectView.as_view()),
    path("skills/<uuid:pk>/export", views.SkillExportView.as_view()),
    path("skills/<uuid:pk>/file", views.SkillFileView.as_view()),
    path("admin/skills", views.AdminSkillListView.as_view()),
    path("admin/skills/pending", views.PendingSkillsView.as_view()),
    path("admin/skills/executions", views.SkillExecutionsView.as_view()),
    path("admin/skills/<uuid:pk>", views.SkillEnabledView.as_view()),
    path("admin/skill-versions/<uuid:pk>/review", views.ReviewSkillView.as_view()),
    path("admin/skill-versions/<uuid:pk>/file", views.ReviewFileView.as_view()),
]
