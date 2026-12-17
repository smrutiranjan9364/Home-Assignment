"""HTTP API views, grouped by area. Re-exported so `tracking.views.X` keeps working."""

from tracking.api.views.assets import AssetViewSet
from tracking.api.views.audit_reports import AuditViewSet, RejectedScanViewSet, ReportViewSet
from tracking.api.views.auth import LoginView, LogoutView, MeView, SettingsView
from tracking.api.views.simulator import SimulatorView
from tracking.api.views.users_roles import RoleViewSet, UserViewSet
from tracking.api.views.zones import ReaderViewSet, ZoneViewSet

__all__ = [
    "AssetViewSet",
    "AuditViewSet",
    "LoginView",
    "LogoutView",
    "MeView",
    "ReaderViewSet",
    "RejectedScanViewSet",
    "ReportViewSet",
    "RoleViewSet",
    "SettingsView",
    "SimulatorView",
    "UserViewSet",
    "ZoneViewSet",
]
