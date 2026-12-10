import csv
import io
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncHour
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .authentication import clear_session_cookie, set_session_cookie
from .config import MAX_UNSEEN, MIN_UNSEEN, set_unseen_seconds, unseen_seconds
from .models import (
    Asset,
    AuditLog,
    Movement,
    Permission,
    Profile,
    Reader,
    Report,
    Role,
    Zone,
)
from .permissions import audit, codes, scoped_assets, scoped_movements, zone_ids
from .serializers import (
    AssetSerializer,
    AuditSerializer,
    MovementSerializer,
    PermissionSerializer,
    ReaderSerializer,
    ReportSerializer,
    RoleSerializer,
    UserSerializer,
    ZoneSerializer,
)
from .services import notify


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
        return {"unseen_seconds": unseen_seconds(), "default_unseen_seconds": settings.UNSEEN_SECONDS}

    def get(self, request):
        return Response(self.payload())

    def put(self, request):
        value = request.data.get("unseen_seconds")
        if type(value) is not int or not MIN_UNSEEN <= value <= MAX_UNSEEN:
            raise ValidationError(
                {"unseen_seconds": f"Use a whole number of seconds between {MIN_UNSEEN} and {MAX_UNSEEN}."}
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


class AuditedViewSet(viewsets.ModelViewSet):
    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        with transaction.atomic():
            obj = serializer.save()
            audit(
                self.request,
                f"{obj._meta.model_name}.create",
                obj.pk,
                after=dict(serializer.data),
            )
            notify([getattr(obj, "current_zone_id", None), getattr(obj, "zone_id", None)])

    def perform_update(self, serializer):
        before = dict(self.get_serializer(serializer.instance).data)
        with transaction.atomic():
            obj = serializer.save()
            audit(
                self.request,
                f"{obj._meta.model_name}.update",
                obj.pk,
                before=before,
                after=dict(serializer.data),
            )
            notify([getattr(obj, "current_zone_id", None), getattr(obj, "zone_id", None)])

    def perform_destroy(self, instance):
        before = dict(self.get_serializer(instance).data)
        with transaction.atomic():
            audit(
                self.request,
                f"{instance._meta.model_name}.delete",
                instance.pk,
                before=before,
            )
            from django.db.models.deletion import ProtectedError

            try:
                instance.delete()
            except ProtectedError:
                raise ValidationError("This record is in use and cannot be deleted.")
            notify(
                [
                    getattr(instance, "current_zone_id", None),
                    getattr(instance, "custody_zone_id", None),
                    getattr(instance, "zone_id", None),
                ]
            )


class AssetViewSet(AuditedViewSet):
    serializer_class = AssetSerializer
    permission_codes = {
        "list": "asset.view",
        "retrieve": "asset.view",
        "create": "asset.create",
        "update": "asset.edit",
        "partial_update": "asset.edit",
        "destroy": "asset.deactivate",
        "deactivate": "asset.deactivate",
        "movements": "asset.view",
        "move": "asset.move",
        "acknowledge": "alert.acknowledge",
        "label": "asset.view",
        "bulk_import": "asset.import",
    }

    def get_queryset(self):
        qs = scoped_assets(
            self.request.user,
            Asset.objects.select_related("current_zone").order_by("name", "id"),
        )
        params = self.request.query_params
        if params.get("search"):
            q = params["search"]
            qs = qs.filter(
                Q(name__icontains=q) | Q(tag_id__icontains=q) | Q(assigned_to__icontains=q)
            )
        for key, field in [("zone", "current_zone_id"), ("category", "category")]:
            if params.get(key):
                if key == "zone" and not params[key].isdigit():
                    raise ValidationError("Invalid zone")
                qs = qs.filter(**{field: params[key]})
        ordering = params.get("ordering", "")
        sort_fields = {
            "name": "name",
            "category": "category",
            "zone": "current_zone__name",
            "assigned_to": "assigned_to",
            "last_seen": "last_seen",
            "tag": "tag_id",
        }
        if ordering.lstrip("-") in sort_fields:
            field = sort_fields[ordering.lstrip("-")]
            qs = qs.order_by(f"-{field}" if ordering.startswith("-") else field, "id")
        if params.get("active", "true") != "all":
            qs = qs.filter(active=params.get("active", "true") == "true")
        if params.get("unseen") == "true":
            cutoff = timezone.now() - timedelta(seconds=unseen_seconds())
            qs = qs.filter(
                Q(last_seen__lt=cutoff) | Q(last_seen__isnull=True, created_at__lt=cutoff),
                active=True,
            )
        if self.action in (
            "update",
            "partial_update",
            "destroy",
            "deactivate",
            "move",
            "acknowledge",
        ):
            qs = qs.select_for_update(of=("self",))
        return qs

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def deactivate(self, request, pk=None):
        obj = self.get_object()
        before = AssetSerializer(obj).data
        with transaction.atomic():
            obj.active = False
            obj.save(update_fields=["active"])
            audit(
                request,
                "asset.deactivate",
                obj.pk,
                before=before,
                after=AssetSerializer(obj).data,
            )
            notify([obj.current_zone_id])
        return Response(AssetSerializer(obj).data)

    @action(detail=True, methods=["get"])
    def movements(self, request, pk=None):
        asset = self.get_object()
        qs = scoped_movements(
            request.user,
            asset.movements.select_related("asset", "from_zone", "to_zone", "actor"),
        )
        return self.get_paginated_response(
            MovementSerializer(self.paginate_queryset(qs), many=True).data
        )

    @action(detail=True, methods=["get"])
    def label(self, request, pk=None):
        from .labels import label_pdf

        asset = self.get_object()
        response = HttpResponse(label_pdf(asset), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="label-{asset.pk}.pdf"'
        return response

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def move(self, request, pk=None):
        visible = self.get_object()
        if "zone" not in request.data:
            raise ValidationError({"zone": "Provide a zone ID or null for check-out."})
        target = request.data.get("zone")
        zone = None
        if target is not None:
            if type(target) is not int:
                raise ValidationError({"zone": "Use a zone ID or null for check-out."})
            zone = Zone.objects.filter(pk=target).first()
            if not zone:
                raise ValidationError("Unknown zone.")
        ids = zone_ids(request.user)
        if ids is not None and zone and zone.id not in ids:
            raise PermissionDenied("Destination is outside your scope.")
        with transaction.atomic():
            obj = scoped_assets(request.user, Asset.objects.select_for_update()).get(pk=visible.pk)
            if not obj.active:
                raise ValidationError("Asset is inactive.")
            before = AssetSerializer(obj).data
            old = obj.current_zone_id
            if old == target:
                raise ValidationError("Asset is already at this location.")
            Movement.objects.create(
                asset=obj,
                from_zone_id=old,
                to_zone=zone,
                actor=request.user,
                source="manual",
            )
            obj.custody_zone_id = None if zone else old
            obj.current_zone = zone
            obj.last_seen = timezone.now()
            obj.alert_acknowledged_at = None
            obj.save()
            audit(
                request,
                "asset.move",
                obj.pk,
                before=before,
                after=AssetSerializer(obj).data,
            )
            notify([old, target])
        return Response(AssetSerializer(obj).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def acknowledge(self, request, pk=None):
        obj = self.get_object()
        if not obj.unseen:
            raise ValidationError("Asset does not have an unseen alert.")
        if obj.alert_acknowledged_at:
            raise ValidationError("Alert is already acknowledged.")
        with transaction.atomic():
            before = AssetSerializer(obj).data
            obj.alert_acknowledged_at = timezone.now()
            obj.save(update_fields=["alert_acknowledged_at"])
            audit(
                request,
                "alert.acknowledge",
                obj.pk,
                before=before,
                after=AssetSerializer(obj).data,
            )
            notify([obj.current_zone_id])
        return Response(AssetSerializer(obj).data)

    @action(detail=False, methods=["post"], url_path="import")
    def bulk_import(self, request):
        file = request.FILES.get("file")
        if not file or file.size > 2 * 1024 * 1024:
            raise ValidationError("Upload a CSV file up to 2 MB.")
        try:
            reader = csv.DictReader(io.StringIO(file.read().decode("utf-8-sig")))
            if not {"name", "tag_id", "category"} <= set(reader.fieldnames or []):
                raise ValidationError(
                    "Required columns: name, tag_id, category. Optional: assigned_to, current_zone."
                )
            rows = list(reader)
        except (UnicodeDecodeError, csv.Error):
            raise ValidationError("Invalid UTF-8 CSV.")
        if not 1 <= len(rows) <= 1000:
            raise ValidationError("Import 1–1000 rows at a time.")
        with transaction.atomic():
            for i, row in enumerate(rows, 2):
                values = {
                    k: v
                    for k, v in row.items()
                    if k in ("name", "tag_id", "category", "assigned_to", "current_zone")
                }
                if not values.get("current_zone"):
                    values["current_zone"] = None
                serializer = self.get_serializer(data=values)
                if not serializer.is_valid():
                    raise ValidationError({"row": i, "errors": serializer.errors})
                self.perform_create(serializer)
            audit(request, "asset.import", after={"count": len(rows)})
        return Response({"created": len(rows)}, status=201)


class ZoneViewSet(AuditedViewSet):
    pagination_class = None
    serializer_class = ZoneSerializer
    permission_codes = {
        "list": "dashboard.view",
        "retrieve": "dashboard.view",
        "summary": "dashboard.view",
        "hourly": "dashboard.view",
        "create": "infrastructure.manage",
        "update": "infrastructure.manage",
        "partial_update": "infrastructure.manage",
        "destroy": "infrastructure.manage",
    }

    def get_queryset(self):
        ids = zone_ids(self.request.user)
        qs = Zone.objects.order_by("id")
        return qs if ids is None else qs.filter(pk__in=ids)

    @action(detail=False)
    def hourly(self, request):
        """Movements into each visible zone per hour for the last 24 hours (scoped)."""
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        start = now - timedelta(hours=23)
        zones = list(self.get_queryset())
        rows = (
            scoped_movements(request.user, Movement.objects.filter(timestamp__gte=start))
            .filter(to_zone__in=zones)
            .annotate(hour=TruncHour("timestamp"))
            .values("hour", "to_zone")
            .annotate(n=Count("id"))
        )
        counts = {(r["hour"], r["to_zone"]): r["n"] for r in rows}
        hours = [start + timedelta(hours=i) for i in range(24)]
        return Response(
            {
                "hours": [h.isoformat() for h in hours],
                "series": [
                    {"zone": z.id, "name": z.name, "data": [counts.get((h, z.id), 0) for h in hours]}
                    for z in zones
                ],
            }
        )

    @action(detail=False)
    def summary(self, request):
        result = []
        for zone in self.get_queryset():
            assets = Asset.objects.filter(current_zone=zone, active=True).order_by("name")
            result.append(
                {
                    **ZoneSerializer(zone).data,
                    "count": assets.count(),
                    "assets": AssetSerializer(assets, many=True).data,
                }
            )
        return Response(result)


class ReaderViewSet(AuditedViewSet):
    pagination_class = None
    serializer_class = ReaderSerializer
    permission_codes = {
        "list": "dashboard.view",
        "retrieve": "dashboard.view",
        "create": "infrastructure.manage",
        "update": "infrastructure.manage",
        "partial_update": "infrastructure.manage",
        "destroy": "infrastructure.manage",
    }

    def get_queryset(self):
        qs = Reader.objects.select_related("zone").order_by("reader_id")
        ids = zone_ids(self.request.user)
        return qs if ids is None else qs.filter(zone_id__in=ids)


class RoleViewSet(AuditedViewSet):
    pagination_class = None
    serializer_class = RoleSerializer
    queryset = Role.objects.prefetch_related("permissions").order_by("id")
    permission_codes = {
        "list": "user.manage",
        "retrieve": "role.manage",
        "create": "role.manage",
        "update": "role.manage",
        "partial_update": "role.manage",
        "destroy": "role.manage",
        "catalog": "role.manage",
    }

    @action(detail=False)
    def catalog(self, request):
        return Response(PermissionSerializer(Permission.objects.order_by("code"), many=True).data)

    def get_permissions(self):
        # A custom role with role.manage can also list roles.
        if self.action == "list" and "role.manage" in codes(self.request.user):
            self.permission_codes = {**self.permission_codes, "list": "role.manage"}
        return super().get_permissions()

    def perform_update(self, serializer):
        if serializer.instance.protected:
            raise ValidationError("The protected recovery role cannot be edited.")
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        if instance.protected:
            raise ValidationError("The protected recovery role cannot be deleted.")
        super().perform_destroy(instance)


class UserViewSet(viewsets.ModelViewSet):
    serializer_class = UserSerializer
    queryset = (
        User.objects.select_related("profile__role")
        .prefetch_related("profile__zones")
        .order_by("id")
    )
    permission_codes = {
        a: "user.manage"
        for a in [
            "list",
            "retrieve",
            "create",
            "update",
            "partial_update",
            "controls",
            "summary",
        ]
    }

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        if params.get("search"):
            q = params["search"]
            qs = qs.filter(
                Q(username__icontains=q) | Q(first_name__icontains=q) | Q(email__icontains=q)
            )
        if params.get("role", "").isdigit():
            qs = qs.filter(profile__role_id=params["role"])
        status = params.get("status")
        if status == "active":
            qs = qs.filter(is_active=True, profile__locked=False)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        elif status == "locked":
            qs = qs.filter(profile__locked=True)
        elif status == "reset":
            qs = qs.filter(profile__must_reset_password=True)
        return qs

    @action(detail=False)
    def summary(self, request):
        users = User.objects.all()
        return Response(
            {
                "total": users.count(),
                "active": users.filter(is_active=True, profile__locked=False).count(),
                "inactive": users.filter(is_active=False).count(),
                "locked": users.filter(profile__locked=True).count(),
                "reset": users.filter(profile__must_reset_password=True).count(),
            }
        )

    def save_user(self, request, obj=None):
        data = request.data
        privileged = "role.manage" in codes(request.user)
        if obj and obj.pk == request.user.pk:
            raise ValidationError("Use another administrator to change your account.")
        if obj and not privileged and (obj.profile.role.protected or "role.manage" in codes(obj)):
            raise PermissionDenied("Cannot manage privileged administrators.")
        role_id = data.get("role", obj.profile.role_id if obj else None)
        if not isinstance(role_id, int):
            raise ValidationError("Choose a role.")
        role = Role.objects.filter(pk=role_id).first()
        if not role:
            raise ValidationError("Choose a role.")
        if not privileged and (
            role.protected or role.permissions.filter(code="role.manage").exists()
        ):
            raise PermissionDenied("Cannot assign privileged roles.")
        zone_values = data.get(
            "zones", list(obj.profile.zones.values_list("pk", flat=True)) if obj else []
        )
        if not isinstance(zone_values, list) or any(type(z) is not int for z in zone_values):
            raise ValidationError("Invalid zones.")
        if Zone.objects.filter(pk__in=zone_values).count() != len(set(zone_values)):
            raise ValidationError("Unknown zone.")
        if role.scope == "zones" and not zone_values:
            raise ValidationError("Assign at least one zone.")
        before = UserSerializer(obj).data if obj else None
        if not obj:
            username = data.get("username", "")
            if not isinstance(username, str) or not username.strip() or len(username) > 150:
                raise ValidationError("A username is required (max 150 characters).")
            if User.objects.filter(username=username).exists():
                raise ValidationError("Username already exists.")
            password_check(data.get("password"))
            obj = User.objects.create_user(username=username, password=data["password"])
            Profile.objects.create(user=obj, role=role, must_reset_password=True)
        if "is_active" in data and not isinstance(data["is_active"], bool):
            raise ValidationError("is_active must be boolean")
        obj.first_name = str(data.get("first_name", obj.first_name))[:150]
        obj.email = str(data.get("email", obj.email))[:254]
        obj.is_active = data.get("is_active", obj.is_active)
        obj.save()
        p = obj.profile
        p.role = role
        p.save()
        p.zones.set(zone_values)
        Token.objects.filter(user=obj).delete()
        audit(
            request,
            "user.update" if before else "user.create",
            obj.pk,
            before=before,
            after=UserSerializer(obj).data,
        )
        return obj

    def create(self, request):
        with transaction.atomic():
            obj = self.save_user(request)
        return Response(UserSerializer(obj).data, status=201)

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            obj = self.save_user(request, self.get_object())
        return Response(UserSerializer(obj).data)

    @action(detail=True, methods=["post"])
    def controls(self, request, pk=None):
        obj = self.get_object()
        if obj.pk == request.user.pk:
            raise ValidationError("Cannot apply controls to yourself.")
        if "role.manage" not in codes(request.user) and (
            obj.profile.role.protected or "role.manage" in codes(obj)
        ):
            raise PermissionDenied()
        command = request.data.get("action")
        if command not in ("unlock", "force_reset"):
            raise ValidationError("Use unlock or force_reset.")
        with transaction.atomic():
            before = UserSerializer(obj).data
            p = obj.profile
            if command == "unlock":
                p.locked, p.failed_logins, p.locked_at = False, 0, None
            else:
                p.must_reset_password = True
            p.save()
            Token.objects.filter(user=obj).delete()
            audit(
                request,
                f"user.{command}",
                obj.pk,
                before=before,
                after=UserSerializer(obj).data,
            )
        return Response(UserSerializer(obj).data)


class AuditViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditSerializer
    permission_codes = {"list": "audit.view", "retrieve": "audit.view"}

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor").all()
        for key in ("action", "target"):
            if self.request.query_params.get(key):
                qs = qs.filter(**{f"{key}__icontains": self.request.query_params[key]})
        if self.request.query_params.get("actor"):
            qs = qs.filter(actor__username__icontains=self.request.query_params["actor"])
        return qs


class ReportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ReportSerializer
    queryset = Report.objects.order_by("-day")
    permission_codes = {
        "list": "report.download",
        "retrieve": "report.download",
        "download": "report.download",
    }

    @action(detail=False)
    def download(self, request):
        from .tasks import movement_csv

        raw = request.query_params.get("day", timezone.localdate().isoformat())
        try:
            day = parse_date(raw)
        except (ValueError, TypeError):
            day = None
        if not day:
            raise ValidationError("Use a date in YYYY-MM-DD format.")
        # Always apply current scope. Never expose a global worker-generated file.
        qs = scoped_movements(request.user, Movement.objects.filter(timestamp__date=day))
        content = movement_csv(qs)
        audit(request, "report.download", day)
        response = HttpResponse(content, content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="trackpoint-{day}.csv"'
        return response
