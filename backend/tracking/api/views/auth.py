"""Login, session, settings and logout endpoints."""

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from tracking.api.authentication import clear_session_cookie, set_session_cookie
from tracking.api.permissions import audit, codes
from tracking.api.serializers import (
    ZoneSerializer,
)
from tracking.models import (
    Profile,
    Zone,
)
from tracking.services.notifications import notify
from tracking.services.runtime_settings import (
    MAX_UNSEEN,
    MIN_UNSEEN,
    set_unseen_seconds,
    unseen_seconds,
)


def password_check(value, user=None):
    if not isinstance(value, str):
        raise ValidationError({"password": "A password is required."})
    try:
        validate_password(value, user)
    except DjangoValidationError as exc:
        raise ValidationError({"password": exc.messages})


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    # Per-client-IP limit on sign-in attempts (settings: THROTTLE_LOGIN).
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        username, password = (
            request.data.get("username", ""),
            request.data.get("password", ""),
        )
        if not isinstance(username, str) or not isinstance(password, str):
            raise ValidationError("Invalid credentials")
        with transaction.atomic():
            user = User.objects.filter(username=username).first()
            p = Profile.objects.select_for_update().filter(user=user).first() if user else None
            if p and p.locked and p.locked_at:
                # Lockouts expire, so a stranger cannot lock someone out permanently.
                if (timezone.now() - p.locked_at).total_seconds() >= settings.LOCKOUT_SECONDS:
                    p.locked, p.failed_logins, p.locked_at = False, 0, None
                    p.save(update_fields=["locked", "failed_logins", "locked_at"])
            valid = user.check_password(password) if user else False
            if not user:
                User().set_password(password)  # Hash unknown passwords too.
            if not p or p.locked or not user.is_active or not valid:
                if p and not p.locked and user.is_active:
                    p.failed_logins += 1
                    p.locked = p.failed_logins >= 5
                    p.locked_at = timezone.now() if p.locked else None
                    p.save()
                    if p.locked:
                        Token.objects.filter(user=user).delete()
                audit(request, "login.failed", username[:150])
                return Response(
                    {"detail": "Invalid credentials or account locked. Contact an administrator."},
                    status=401,
                )
            p.failed_logins = 0
            p.save(update_fields=["failed_logins"])
            Token.objects.filter(user=user).delete()
            token = Token.objects.create(user=user)
            request.user = user
            audit(request, "login", user.pk)
            response = Response({"token": token.key, "must_reset_password": p.must_reset_password})
            set_session_cookie(response, request, token.key)
            return response


class MeView(APIView):
    permission_codes = {"get": "authenticated", "post": "authenticated"}
    allow_reset = True

    def get(self, request):
        p = request.user.profile
        zones = Zone.objects.all() if p.role.scope == "all" else p.zones.all()
        return Response(
            {
                "id": request.user.id,
                "username": request.user.username,
                "name": request.user.first_name or request.user.username,
                "role": p.role.name,
                "scope": p.role.scope,
                "permissions": sorted(codes(request.user)),
                "zones": ZoneSerializer(zones, many=True).data,
                "must_reset_password": p.must_reset_password,
            }
        )

    def post(self, request):
        password = request.data.get("password")
        if not request.user.check_password(request.data.get("current_password", "")):
            raise ValidationError("Current password is incorrect.")
        password_check(password, request.user)
        if request.user.check_password(password):
            raise ValidationError("Choose a password different from the current one.")
        with transaction.atomic():
            request.user.set_password(password)
            request.user.save()
            p = request.user.profile
            p.must_reset_password = False
            p.save()
            Token.objects.filter(user=request.user).delete()
            token = Token.objects.create(user=request.user)
            audit(request, "user.password_changed", request.user.pk)
        response = Response({"token": token.key})
        set_session_cookie(response, request, token.key)
        return response


class SettingsView(APIView):
    """Dashboard-editable runtime settings (currently the unseen-alert threshold)."""

    permission_codes = {"get": "dashboard.view", "put": "infrastructure.manage"}

    def payload(self):
        return {
            "unseen_seconds": unseen_seconds(),
            "default_unseen_seconds": settings.UNSEEN_SECONDS,
        }

    def get(self, request):
        return Response({**self.payload(), "simulator_controls": settings.SIMULATOR_CONTROLS})

    def put(self, request):
        value = request.data.get("unseen_seconds")
        if type(value) is not int or not MIN_UNSEEN <= value <= MAX_UNSEEN:
            raise ValidationError(
                {
                    "unseen_seconds": f"Use a whole number of seconds between {MIN_UNSEEN} and {MAX_UNSEEN}."
                }
            )
        with transaction.atomic():
            before = self.payload()
            set_unseen_seconds(value)
            audit(request, "settings.update", "unseen_seconds", before=before, after=self.payload())
            notify(list(Zone.objects.values_list("id", flat=True)))
        return Response(self.payload())


class LogoutView(APIView):
    permission_codes = {"post": "authenticated"}
    allow_reset = True

    def post(self, request):
        audit(request, "logout", request.user.pk)
        Token.objects.filter(user=request.user).delete()
        response = Response(status=204)
        clear_session_cookie(response)
        return response
