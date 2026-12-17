from django.urls import include, path
from rest_framework.routers import DefaultRouter

from tracking.views import (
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
    path("api/login/", LoginView.as_view()),
    path("api/logout/", LogoutView.as_view()),
    path("api/me/", MeView.as_view()),
    path("api/settings/", SettingsView.as_view()),
    path("api/simulator/scan/", SimulatorView.as_view()),
    path("api/", include(router.urls)),
]
