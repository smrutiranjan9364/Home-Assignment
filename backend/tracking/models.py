from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

from tracking.services.runtime_settings import unseen_seconds


class Zone(models.Model):
    name = models.CharField(max_length=80, unique=True)

    def __str__(self):
        return self.name


class Permission(models.Model):
    code = models.CharField(max_length=60, unique=True)
    description = models.CharField(max_length=160)


class Role(models.Model):
    name = models.CharField(max_length=80, unique=True)
    permissions = models.ManyToManyField(Permission)
    scope = models.CharField(
        max_length=10,
        choices=[("all", "All zones"), ("zones", "Assigned zones")],
        default="zones",
    )
    protected = models.BooleanField(default=False)


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.ForeignKey(Role, on_delete=models.PROTECT)
    zones = models.ManyToManyField(Zone)
    failed_logins = models.PositiveIntegerField(default=0)
    locked = models.BooleanField(default=False)
    locked_at = models.DateTimeField(null=True, blank=True)
    must_reset_password = models.BooleanField(default=False)


class Reader(models.Model):
    reader_id = models.CharField(max_length=80, unique=True)
    zone = models.ForeignKey(Zone, on_delete=models.PROTECT)
    last_heartbeat = models.DateTimeField(null=True, blank=True)

    @property
    def online(self):
        return bool(
            self.last_heartbeat and (timezone.now() - self.last_heartbeat).total_seconds() <= 90
        )


class Asset(models.Model):
    name = models.CharField(max_length=120)
    tag_id = models.CharField(max_length=80, unique=True)
    category = models.CharField(max_length=80)
    assigned_to = models.CharField(max_length=120, blank=True)
    current_zone = models.ForeignKey(Zone, null=True, blank=True, on_delete=models.PROTECT)
    custody_zone = models.ForeignKey(
        Zone,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="checked_out_assets",
    )
    last_seen = models.DateTimeField(null=True, blank=True)
    active = models.BooleanField(default=True)
    alert_acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    @property
    def unseen(self):
        return (
            self.active
            and (timezone.now() - (self.last_seen or self.created_at)).total_seconds()
            > unseen_seconds()
        )


class ScanEvent(models.Model):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE)
    reader = models.ForeignKey(Reader, on_delete=models.PROTECT)
    rssi = models.FloatField()
    timestamp = models.DateTimeField(db_index=True)
    received_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["asset", "reader", "-timestamp"])]


class Movement(models.Model):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="movements")
    from_zone = models.ForeignKey(Zone, null=True, on_delete=models.PROTECT, related_name="+")
    to_zone = models.ForeignKey(Zone, null=True, on_delete=models.PROTECT, related_name="+")
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    source = models.CharField(max_length=20, default="rfid")
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-timestamp", "-id"]


class AuditLog(models.Model):
    actor = models.ForeignKey(User, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=160)
    before = models.JSONField(null=True)
    after = models.JSONField(null=True)
    ip = models.GenericIPAddressField(null=True)
    timestamp = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-timestamp", "-id"]


class AppSetting(models.Model):
    """Runtime settings editable from the dashboard (for example the unseen-alert threshold)."""

    key = models.CharField(max_length=60, unique=True)
    value = models.CharField(max_length=200)


class RejectedScan(models.Model):
    """An MQTT message the pipeline refused, kept briefly so bad data is visible, not just logged."""

    topic = models.CharField(max_length=200)
    reader_id = models.CharField(max_length=80, blank=True)
    tag_id = models.CharField(max_length=80, blank=True)
    reason = models.CharField(max_length=200)
    payload = models.TextField(blank=True)
    received_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-received_at", "-id"]


class Report(models.Model):
    day = models.DateField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    filename = models.CharField(max_length=200)
