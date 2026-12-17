import json
import logging
import signal
import time

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.core.management.base import BaseCommand
from django.db import close_old_connections

from tracking.services.ingestion import ingest_heartbeat, ingest_scan, record_rejection

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Consume local MQTT scans and reader heartbeats."

    def handle(self, *args, **options):
        # Persistent session (clean_session=False + fixed client id): the broker queues QoS 1 scans
        # while this process is down and delivers them when it reconnects.
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="trackpoint-consumer",
            protocol=mqtt.MQTTv311,
            clean_session=False,
        )
        client.reconnect_delay_set(min_delay=1, max_delay=30)

        def connected(client, userdata, flags, reason, properties):
            if reason == 0:
                client.subscribe([("factory/+/scans", 1), ("factory/+/status", 1)])
                self.stdout.write("MQTT connected and subscribed")

        def message(client, userdata, msg):
            close_old_connections()
            try:
                if len(msg.payload) > 4096:
                    raise ValueError("Payload too large")
                data = json.loads(msg.payload)
                _, rid, kind = msg.topic.split("/")
                if kind == "scans":
                    ingest_scan(data, rid)
                elif kind == "status":
                    ingest_heartbeat(data, rid)
            except (
                ValueError,
                KeyError,
                ObjectDoesNotExist,
                UnicodeDecodeError,
            ) as exc:
                logger.warning("Rejected MQTT message on %s: %s", msg.topic, exc)
                record_rejection(msg.topic, msg.payload, exc)
            except Exception:
                logger.exception("MQTT ingestion failed")
            finally:
                close_old_connections()

        client.on_connect = connected
        client.on_message = message
        stopped = False

        def stop(*_):
            nonlocal stopped
            stopped = True
            client.disconnect()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        while not stopped:
            try:
                client.connect(settings.MQTT_HOST, settings.MQTT_PORT, 60)
                client.loop_forever(retry_first_connection=True)
            except OSError:
                logger.warning("Broker unavailable; retrying in 3 seconds")
                time.sleep(3)
