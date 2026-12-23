from django.urls import path

from . import views

urlpatterns = [
    path("artifacts", views.ArtifactListView.as_view()),
    path("artifacts/generate", views.GenerateArtifactView.as_view()),
    path("artifacts/import", views.ImportView.as_view()),
    path("artifacts/slide-options", views.SlideOptionsView.as_view()),
    path("artifacts/<uuid:pk>", views.ArtifactDetailView.as_view()),
    path("artifacts/<uuid:pk>/content", views.ArtifactContentView.as_view()),
    path("artifacts/<uuid:pk>/copy", views.ArtifactCopyView.as_view()),
    path("artifacts/<uuid:pk>/versions", views.ArtifactVersionListView.as_view()),
    path("artifacts/<uuid:pk>/versions/<int:number>", views.ArtifactVersionDetailView.as_view()),
    path("artifacts/<uuid:pk>/versions/<int:number>/restore", views.ArtifactRestoreView.as_view()),
    path("artifacts/<uuid:pk>/comments", views.CommentListView.as_view()),
    path("artifacts/<uuid:pk>/comments/<uuid:comment>", views.CommentDetailView.as_view()),
    path("artifacts/<uuid:pk>/files", views.ArtifactFileListView.as_view()),
    path("artifacts/<uuid:pk>/files/<uuid:file>", views.ArtifactFileView.as_view()),
    path("artifacts/<uuid:pk>/assist", views.AssistView.as_view()),
    path("artifacts/<uuid:pk>/export", views.ExportView.as_view()),
    path("studio/jobs/<uuid:pk>", views.StudioJobView.as_view()),
    path("studio/jobs/<uuid:pk>/cancel", views.StudioJobCancelView.as_view()),
    path("studio/jobs/<uuid:pk>/file", views.StudioJobFileView.as_view()),
]
