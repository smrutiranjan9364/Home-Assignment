import json
import logging
import math
from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Asset, Movement, Reader, RejectedScan, ScanEvent

logger = logging.getLogger(__name__)


def notify(zones):
    # Invalidation only, never asset data. Clients fetch fresh permission-scoped state.
    def send():
        try:
            layer = get_channel_layer()
            for group in ["scope_all"] + [f"zone_{z}" for z in set(zones) if z is not None]:
                async_to_sync(layer.group_send)(group, {"type": "refresh", "scope": group})
        except Exception:
            logger.exception("Live notification failed; dashboard will retry via polling")

    transaction.on_commit(send)


def event_time(value):
    if not isinstance(value, str):
        raise ValueError("ts must be an ISO 8601 string")
    try:
        dt = parse_datetime(value)
    except (ValueError, TypeError):
        dt = None
    if not dt or timezone.is_naive(dt):
        raise ValueError("ts must include timezone")
    if dt > timezone.now() + timedelta(seconds=30):
        raise ValueError("Future timestamp")
    if dt < timezone.now() - timedelta(days=1):
        raise ValueError("Event is too old")
    return dt


@transaction.atomic
def ingest_scan(data, topic_reader=None):
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    rid = data.get("reader_id")
    if topic_reader and rid != topic_reader:
        raise ValueError("Topic reader mismatch")
    ts = event_time(data.get("ts"))
    try:
        rssi = float(data["rssi"])
    except (KeyError, ValueError, TypeError):
        raise ValueError("Invalid RSSI")
    if not math.isfinite(rssi) or not -150 <= rssi <= 0:
        raise ValueError("Invalid RSSI")
    reader = Reader.objects.get(reader_id=rid)
    asset = Asset.objects.select_for_update().get(tag_id=data.get("tag_id"), active=True)
    # Serialized per asset, so simultaneous consumers cannot double-record movement.
    if asset.last_seen and ts <= asset.last_seen:
        return "stale"
    recent = ScanEvent.objects.filter(asset=asset, reader=reader).order_by("-timestamp").first()
    duplicate = recent and (ts - recent.timestamp).total_seconds() < 10
    if duplicate:
        # Keep presence fresh while suppressing duplicate events.
        asset.last_seen = ts
        asset.alert_acknowledged_at = None
        asset.save(update_fields=["last_seen", "alert_acknowledged_at"])
        return "duplicate"
    old = asset.current_zone_id
    ScanEvent.objects.create(asset=asset, reader=reader, timestamp=ts, rssi=rssi)
    if old != reader.zone_id:
        Movement.objects.create(asset=asset, from_zone_id=old, to_zone=reader.zone, timestamp=ts)
    asset.current_zone = reader.zone
    asset.custody_zone = None
    asset.last_seen = ts
    asset.alert_acknowledged_at = None
    asset.save(
        update_fields=[
            "current_zone",
            "custody_zone",
            "last_seen",
            "alert_acknowledged_at",
        ]
    )
    notify([old, reader.zone_id])
    return "accepted"


@transaction.atomic
def ingest_heartbeat(data, topic_reader):
    if not isinstance(data, dict) or data.get("reader_id") != topic_reader:
        raise ValueError("Topic reader mismatch")
    event_time(data.get("ts"))
    reader = Reader.objects.select_for_update().get(reader_id=topic_reader)
    reader.last_heartbeat = timezone.now()
    reader.save(update_fields=["last_heartbeat"])
    notify([reader.zone_id])


KEEP_REJECTED = 500


def rejection_reason(exc):
    """Short human-readable reason for a refused MQTT message."""
    if isinstance(exc, json.JSONDecodeError):
        return "Malformed JSON"
    if isinstance(exc, UnicodeDecodeError):
        return "Payload is not valid UTF-8"
    if isinstance(exc, Reader.DoesNotExist):
        return "Unknown reader"
    if isinstance(exc, Asset.DoesNotExist):
        return "Unknown or inactive tag"
    if isinstance(exc, KeyError):
        return f"Missing field {exc}"
    return str(exc) or exc.__class__.__name__


def record_rejection(topic, raw, exc):
    """Store a refused message for the dashboard. Never raises: bookkeeping must not stop ingestion."""
    try:
        text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        data = data if isinstance(data, dict) else {}
        parts = topic.split("/")
        row = RejectedScan.objects.create(
            topic=topic[:200],
            reader_id=str(data.get("reader_id") or (parts[1] if len(parts) == 3 else ""))[:80],
            tag_id=str(data.get("tag_id") or "")[:80],
            reason=rejection_reason(exc)[:200],
            payload=text[:1000],
        )
        cutoff = list(
            RejectedScan.objects.order_by("-id").values_list("id", flat=True)[KEEP_REJECTED : KEEP_REJECTED + 1]
        )
        if cutoff:
            RejectedScan.objects.filter(pk__lte=cutoff[0]).delete()
        notify([])
        return row
    except Exception:
        logger.exception("Could not record rejected message")
