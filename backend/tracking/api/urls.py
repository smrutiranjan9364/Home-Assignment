"""URL routes of the tracking REST API (mounted under /api/)."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from tracking.api.views import (
    AssetViewSet,
    AuditViewSet,
    LoginView,
    LogoutView,
    MeView,
    ReaderViewSet,
    RejectedScanViewSet,
    ReportViewSet,
    RoleViewSet,
    SettingsView,
    SimulatorView,
    UserViewSet,
    ZoneViewSet,
)

router = DefaultRouter()
for prefix, view, name in [
    ("assets", AssetViewSet, "asset"),
    ("zones", ZoneViewSet, "zone"),
    ("readers", ReaderViewSet, "reader"),
    ("roles", RoleViewSet, "role"),
    ("users", UserViewSet, "user"),
    ("audit", AuditViewSet, "audit"),
    ("reports", ReportViewSet, "report"),
    ("rejected-scans", RejectedScanViewSet, "rejected-scan"),
]:
    router.register(prefix, view, basename=name)
urlpatterns = [
    path("login/", LoginView.as_view()),
    path("logout/", LogoutView.as_view()),
    path("me/", MeView.as_view()),
    path("settings/", SettingsView.as_view()),
    path("simulator/scan/", SimulatorView.as_view()),
    path("", include(router.urls)),
]
