"""Role and user management endpoints."""

from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from tracking.api.permissions import audit, codes
from tracking.api.serializers import (
    PermissionSerializer,
    RoleSerializer,
    UserSerializer,
)
from tracking.api.views.auth import password_check
from tracking.api.views.base import AuditedViewSet
from tracking.models import (
    Permission,
    Profile,
    Role,
    Zone,
)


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
