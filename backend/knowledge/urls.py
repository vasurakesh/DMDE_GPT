from django.urls import path

from . import views

urlpatterns = [
    path("knowledge/libraries", views.LibraryListView.as_view()),
    path("knowledge/libraries/<uuid:pk>", views.LibraryDetailView.as_view()),
    path("knowledge/libraries/<uuid:pk>/access", views.LibraryAccessView.as_view()),
    path("knowledge/libraries/<uuid:pk>/documents", views.LibraryDocumentsView.as_view()),
    path("knowledge/my-files", views.MyFilesView.as_view()),
    path("knowledge/documents", views.DocumentListView.as_view()),
    path("knowledge/documents/<uuid:pk>", views.DocumentDetailView.as_view()),
    path("knowledge/documents/<uuid:pk>/access", views.DocumentAccessView.as_view()),
    path("knowledge/documents/<uuid:pk>/versions", views.DocumentVersionsView.as_view()),
    path("knowledge/versions/<uuid:pk>/retry", views.VersionRetryView.as_view()),
    path("knowledge/versions/<uuid:pk>/file", views.VersionFileView.as_view()),
    path("knowledge/versions/<uuid:pk>/pages/<int:number>", views.VersionPageView.as_view()),
    path("knowledge/versions/<uuid:pk>/sections", views.VersionSectionsView.as_view()),
    path("knowledge/versions/<uuid:pk>/changes", views.VersionChangesView.as_view()),
    path("knowledge/chunks/<uuid:pk>", views.ChunkView.as_view()),
    path("knowledge/search", views.SearchView.as_view()),
    path("knowledge/principals", views.PrincipalsView.as_view()),
    path(
        "projects/<uuid:pk>/libraries/<uuid:library>",
        views.ProjectLibraryView.as_view(),
    ),
    path("admin/knowledge", views.KnowledgeStatusView.as_view()),
    path("admin/knowledge/settings", views.RetrievalSettingsView.as_view()),
    path("admin/libraries", views.LibraryOwnersView.as_view()),
    path("admin/libraries/<uuid:pk>", views.LibraryOwnerView.as_view()),
]
