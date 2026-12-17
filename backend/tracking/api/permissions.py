from rest_framework.permissions import BasePermission
from rest_framework.throttling import BaseThrottle

from tracking.models import AuditLog


def profile(user):
    return getattr(user, "profile", None) if user and user.is_authenticated else None


def codes(user):
    p = profile(user)
    return set(p.role.permissions.values_list("code", flat=True)) if p else set()


def zone_ids(user):
    p = profile(user)
    if not p:
        return []
    return None if p.role.scope == "all" else list(p.zones.values_list("id", flat=True))


def scoped_assets(user, qs):
    ids = zone_ids(user)
    from django.db.models import Q

    return (
        qs
        if ids is None
        else qs.filter(
            Q(current_zone_id__in=ids) | Q(current_zone__isnull=True, custody_zone_id__in=ids)
        )
    )


def scoped_movements(user, qs):
    ids = zone_ids(user)
    # Both ends must be visible: never reveal another zone's events.
    if ids is None:
        return qs
    from django.db.models import Q

    return qs.filter(
        Q(from_zone_id__in=ids) | Q(from_zone__isnull=True),
        Q(to_zone_id__in=ids) | Q(to_zone__isnull=True),
    )


def client_ip(request):
    """Real client address. X-Forwarded-For is only read through the configured number of trusted proxies."""
    return BaseThrottle().get_ident(request) or None


def audit(request, action, target="", before=None, after=None):
    AuditLog.objects.create(
        actor=request.user if request.user.is_authenticated else None,
        action=action,
        target=str(target),
        before=before,
        after=after,
        ip=client_ip(request),
    )


class ActionPermission(BasePermission):
    def has_permission(self, request, view):
        p = profile(request.user)
        if not p or not request.user.is_active or p.locked:
            return False
        if p.must_reset_password and not getattr(view, "allow_reset", False):
            return False
        required = getattr(view, "permission_codes", {}).get(
            getattr(view, "action", request.method.lower())
        )
        return required is not None and (
            required == "authenticated" or required in codes(request.user)
        )


def exception_handler(exc, context):
    from rest_framework.views import exception_handler as drf_exception_handler

    response = drf_exception_handler(exc, context)
    if response is not None and response.status_code in (401, 403):
        request = context["request"]
        audit(
            request,
            "request.denied",
            request.path,
            after={"method": request.method, "status": response.status_code},
        )
    return response
