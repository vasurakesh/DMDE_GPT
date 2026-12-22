from django.urls import path

from .views import OverviewView

urlpatterns = [path("admin/overview", OverviewView.as_view())]
