from django.urls import path

from . import views

urlpatterns = [
    path("auth/session", views.SessionView.as_view()),
    path("auth/login", views.LoginView.as_view()),
    path("auth/logout", views.LogoutView.as_view()),
    path("auth/password", views.PasswordView.as_view()),
    path("me/preferences", views.PreferencesView.as_view()),
    path("me/sessions", views.MySessionsView.as_view()),
    path("admin/roles", views.RoleListView.as_view()),
    path("admin/groups", views.GroupListView.as_view()),
    path("admin/groups/<uuid:pk>", views.GroupDetailView.as_view()),
    path("admin/users", views.UserListView.as_view()),
    path("admin/users/<uuid:pk>", views.UserDetailView.as_view()),
    path("admin/users/<uuid:pk>/unlock", views.UserUnlockView.as_view()),
    path("admin/users/<uuid:pk>/logins", views.UserLoginsView.as_view()),
]
