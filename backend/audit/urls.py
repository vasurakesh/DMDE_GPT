from django.urls import path

from .views import AuditLogView

urlpatterns = [path("admin/audit", AuditLogView.as_view())]
