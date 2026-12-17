import re

from django.contrib.auth.models import User
from rest_framework import serializers

from tracking.api.permissions import zone_ids
from tracking.models import Asset, AuditLog, Movement, Permission, Reader, Report, Role, Zone


class ZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = Zone
        fields = ["id", "name"]


class ReaderSerializer(serializers.ModelSerializer):
    zone_name = serializers.CharField(source="zone.name", read_only=True)
    online = serializers.BooleanField(read_only=True)

    class Meta:
        model = Reader
        fields = ["id", "reader_id", "zone", "zone_name", "last_heartbeat", "online"]
        read_only_fields = ["last_heartbeat"]

    def validate_zone(self, value):
        ids = zone_ids(self.context["request"].user)
        if ids is not None and value.pk not in ids:
            raise serializers.ValidationError("Choose one of your assigned zones.")
        return value


TAG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")


class AssetSerializer(serializers.ModelSerializer):
    zone_name = serializers.CharField(source="current_zone.name", read_only=True, default=None)
    unseen = serializers.BooleanField(read_only=True)

    class Meta:
        model = Asset
        fields = [
            "id",
            "name",
            "tag_id",
            "category",
            "assigned_to",
            "current_zone",
            "zone_name",
            "last_seen",
            "active",
            "unseen",
            "alert_acknowledged_at",
        ]
        read_only_fields = ["last_seen", "active", "alert_acknowledged_at"]

    def validate_tag_id(self, value):
        if not TAG_PATTERN.match(value):
            raise serializers.ValidationError(
                "Use letters, numbers, dots, colons, dashes or underscores (no spaces), up to 80 characters."
            )
        return value

    def validate_current_zone(self, value):
        ids = zone_ids(self.context["request"].user)
        if ids is not None and (value is None or value.id not in ids):
            raise serializers.ValidationError("Choose one of your assigned zones.")
        if self.instance and value != self.instance.current_zone:
            raise serializers.ValidationError("Use manual check-in/out to change location.")
        return value

    def validate(self, attrs):
        if (
            self.instance is None
            and zone_ids(self.context["request"].user) is not None
            and not attrs.get("current_zone")
        ):
            raise serializers.ValidationError({"current_zone": "An assigned zone is required."})
        return attrs


class MovementSerializer(serializers.ModelSerializer):
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    tag_id = serializers.CharField(source="asset.tag_id", read_only=True)
    from_zone_name = serializers.CharField(source="from_zone.name", default=None)
    to_zone_name = serializers.CharField(source="to_zone.name", default=None)
    actor_name = serializers.CharField(source="actor.username", default=None)

    class Meta:
        model = Movement
        fields = [
            "id",
            "asset",
            "asset_name",
            "tag_id",
            "from_zone_name",
            "to_zone_name",
            "timestamp",
            "source",
            "actor_name",
        ]


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SlugRelatedField(
        many=True, slug_field="code", queryset=Permission.objects.all()
    )

    class Meta:
        model = Role
        fields = ["id", "name", "scope", "protected", "permissions"]
        read_only_fields = ["protected"]


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ["code", "description"]


class UserSerializer(serializers.ModelSerializer):
    role = serializers.IntegerField(source="profile.role_id", read_only=True)
    role_name = serializers.CharField(source="profile.role.name", read_only=True)
    zones = serializers.PrimaryKeyRelatedField(source="profile.zones", many=True, read_only=True)
    locked = serializers.BooleanField(source="profile.locked", read_only=True)
    must_reset_password = serializers.BooleanField(
        source="profile.must_reset_password", read_only=True
    )

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "email",
            "is_active",
            "role",
            "role_name",
            "zones",
            "locked",
            "must_reset_password",
        ]


class AuditSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.username", default="System")

    class Meta:
        model = AuditLog
        fields = "__all__"


class ReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = ["id", "day", "created_at"]
