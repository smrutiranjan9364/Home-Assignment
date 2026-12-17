"""What the MQTT consumer does with each message, kept apart from the process loop so it is testable.

`process_message` never raises: a bad message is recorded as a rejected scan, and a database that
stays unavailable after a few retries is recorded as a failure instead of silently dropping the scan.
"""

import json
import logging
import time

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import InterfaceError, OperationalError, close_old_connections

from tracking.services.ingestion import ingest_heartbeat, ingest_scan, record_rejection

logger = logging.getLogger(__name__)

SUBSCRIPTIONS = [("factory/+/scans", 1), ("factory/+/status", 1)]
MAX_PAYLOAD_BYTES = 4096
DB_RETRIES = 3
DB_RETRY_DELAY = 1.0  # seconds, multiplied by the attempt number


def mqtt_auth():
    """Broker credentials as a dict for paho (`auth=` / `username_pw_set`), or None when unset."""
    if settings.MQTT_USERNAME:
        return {"username": settings.MQTT_USERNAME, "password": settings.MQTT_PASSWORD}
    return None


def _dispatch(topic, payload):
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ValueError("Payload too large")
    data = json.loads(payload)
    _, reader_id, kind = topic.split("/")
    if kind == "scans":
        return ingest_scan(data, reader_id)
    if kind == "status":
        ingest_heartbeat(data, reader_id)
        return "heartbeat"
    return "ignored"


def process_message(topic, payload, sleep=time.sleep):
    """Ingest one MQTT message. Returns accepted/duplicate/stale/heartbeat/ignored/rejected/failed."""
    close_old_connections()
    try:
        for attempt in range(1, DB_RETRIES + 1):
            try:
                return _dispatch(topic, payload)
            except (OperationalError, InterfaceError):
                if attempt == DB_RETRIES:
                    raise
                logger.warning("Database error on %s (attempt %s); retrying", topic, attempt)
                close_old_connections()
                sleep(DB_RETRY_DELAY * attempt)
    except (ValueError, KeyError, ObjectDoesNotExist, UnicodeDecodeError) as exc:
        logger.warning("Rejected MQTT message on %s: %s", topic, exc)
        record_rejection(topic, payload, exc)
        return "rejected"
    except Exception as exc:
        logger.exception("MQTT ingestion failed on %s", topic)
        record_rejection(topic, payload, exc)
        return "failed"
    finally:
        close_old_connections()


def build_client(client_id="trackpoint-consumer", clean_session=False, on_subscribed=None):
    """Consumer client: persistent session so the broker queues QoS 1 scans while we are down."""
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=client_id,
        protocol=mqtt.MQTTv311,
        clean_session=clean_session,
    )
    auth = mqtt_auth()
    if auth:
        client.username_pw_set(**auth)
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    def connected(client, userdata, flags, reason, properties):
        if reason == 0:
            client.subscribe(SUBSCRIPTIONS)
            if on_subscribed:
                on_subscribed()

    def message(client, userdata, msg):
        process_message(msg.topic, msg.payload)

    client.on_connect = connected
    client.on_message = message
    return client
