from django.urls import path

from . import views

urlpatterns = [
    path("agents", views.AgentListView.as_view()),
    path("agents/tools", views.ToolListView.as_view()),
    path("admin/agents", views.AdminAgentListView.as_view()),
    path("admin/agents/<uuid:pk>", views.AdminAgentView.as_view()),
    path("admin/sandbox", views.SandboxView.as_view()),
    path("runs", views.RunListView.as_view()),
    path("runs/<uuid:pk>", views.RunView.as_view()),
    path("runs/<uuid:pk>/cancel", views.RunCancelView.as_view()),
    path("runs/<uuid:pk>/retry", views.RunRetryView.as_view()),
    path("runs/<uuid:pk>/plan", views.RunPlanView.as_view()),
    path("runs/<uuid:pk>/notebook", views.RunNotebookView.as_view()),
    path("approvals", views.ApprovalListView.as_view()),
    path("approvals/<uuid:pk>/decide", views.ApprovalDecideView.as_view()),
    path("research", views.ResearchView.as_view()),
    path("analyses", views.AnalysisView.as_view()),
    path("workflows", views.WorkflowListView.as_view()),
    path("workflows/<uuid:pk>", views.WorkflowView.as_view()),
    path("workflows/<uuid:pk>/runs", views.WorkflowStartView.as_view()),
]
