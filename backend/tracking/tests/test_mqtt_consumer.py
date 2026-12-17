import json
import os
import time
import unittest
from datetime import timedelta
from unittest.mock import patch

from django.db import OperationalError
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from tracking.models import Asset, Movement, Reader, RejectedScan
from tracking.services import mqtt_messages
from tracking.services.mqtt_messages import build_client, mqtt_auth, process_message
from tracking.tests.base import MQTT_TEST_SECRET, MQTT_TEST_USER, FixtureMixin


def scan_payload(reader="RDR-ASSEMBLY", tag="TAG-0001", seconds=0, **extra):
    body = {
        "reader_id": reader,
        "tag_id": tag,
        "rssi": -50,
        "ts": (timezone.now() + timedelta(seconds=seconds)).isoformat(),
        **extra,
    }
    return json.dumps(body).encode()


class ProcessMessageTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def test_valid_scan_moves_the_asset(self):
        outcome = process_message("factory/RDR-ASSEMBLY/scans", scan_payload())
        self.assertEqual(outcome, "accepted")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.current_zone_id, self.assembly.id)
        self.assertEqual(Movement.objects.filter(asset=self.asset).count(), 1)

    def test_heartbeat_marks_the_reader_online(self):
        payload = json.dumps(
            {"reader_id": "RDR-ASSEMBLY", "ts": timezone.now().isoformat(), "status": "online"}
        )
        self.assertEqual(
            process_message("factory/RDR-ASSEMBLY/status", payload.encode()), "heartbeat"
        )
        self.assertTrue(Reader.objects.get(reader_id="RDR-ASSEMBLY").online)

    def test_bad_messages_are_rejected_and_recorded(self):
        cases = {
            "malformed json": ("factory/RDR-ASSEMBLY/scans", b"{nope"),
            "unknown tag": ("factory/RDR-ASSEMBLY/scans", scan_payload(tag="GHOST-1")),
            "unknown reader": ("factory/RDR-GHOST/scans", scan_payload(reader="RDR-GHOST")),
            "too large": ("factory/RDR-ASSEMBLY/scans", b"x" * 5000),
            "bad topic": ("factory/scans", scan_payload()),
            "not utf-8": ("factory/RDR-ASSEMBLY/scans", b"\xff\xfe\x00"),
        }
        for label, (topic, payload) in cases.items():
            with self.subTest(label):
                before = RejectedScan.objects.count()
                self.assertEqual(process_message(topic, payload), "rejected")
                self.assertEqual(RejectedScan.objects.count(), before + 1)

    def test_unknown_message_kind_is_ignored(self):
        self.assertEqual(process_message("factory/RDR-ASSEMBLY/other", b"{}"), "ignored")
        self.assertEqual(RejectedScan.objects.count(), 0)

    def test_transient_database_error_is_retried_not_dropped(self):
        real = mqtt_messages.ingest_scan
        calls = []

        def flaky(data, reader_id):
            calls.append(1)
            if len(calls) < 3:
                raise OperationalError("database is locked")
            return real(data, reader_id)

        slept = []
        with patch.object(mqtt_messages, "ingest_scan", flaky):
            outcome = process_message(
                "factory/RDR-ASSEMBLY/scans", scan_payload(), sleep=slept.append
            )
        self.assertEqual(outcome, "accepted")
        self.assertEqual(len(calls), 3)
        self.assertEqual(slept, [1.0, 2.0])  # back-off grows
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.current_zone_id, self.assembly.id)

    def test_database_that_stays_down_is_recorded_not_raised(self):
        with patch.object(mqtt_messages, "ingest_scan", side_effect=OperationalError("down")):
            outcome = process_message(
                "factory/RDR-ASSEMBLY/scans", scan_payload(), sleep=lambda _: None
            )
        self.assertEqual(outcome, "failed")
        self.assertEqual(RejectedScan.objects.count(), 1)

    @override_settings(MQTT_USERNAME="", MQTT_PASSWORD="")
    def test_no_credentials_means_no_auth(self):
        self.assertIsNone(mqtt_auth())

    @override_settings(MQTT_USERNAME=MQTT_TEST_USER, MQTT_PASSWORD=MQTT_TEST_SECRET)
    def test_credentials_are_passed_to_the_client(self):
        self.assertEqual(mqtt_auth(), {"username": MQTT_TEST_USER, "password": MQTT_TEST_SECRET})
        client = build_client()
        self.assertEqual(client._username, MQTT_TEST_USER.encode())


@unittest.skipUnless(
    os.getenv("MQTT_TEST_HOST"),
    "Set MQTT_TEST_HOST (and optionally MQTT_TEST_PORT) to run the real-broker test.",
)
class BrokerIntegrationTests(FixtureMixin, TransactionTestCase):
    """Publishes through a real MQTT broker and waits for the consumer client to update the DB."""

    def setUp(self):
        self.seed()

    def test_scan_published_to_the_broker_moves_the_asset(self):
        host = os.environ["MQTT_TEST_HOST"]
        port = int(os.getenv("MQTT_TEST_PORT", "1883"))
        from paho.mqtt import publish

        client = build_client(client_id="trackpoint-test-consumer", clean_session=True)
        client.connect(host, port, 30)
        client.loop_start()
        try:
            time.sleep(1.5)  # let it subscribe
            publish.single(
                "factory/RDR-ASSEMBLY/scans",
                scan_payload(),
                qos=1,
                hostname=host,
                port=port,
            )
            publish.single(
                "factory/RDR-ASSEMBLY/scans",
                b"{not json",
                qos=1,
                hostname=host,
                port=port,
            )
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                asset = Asset.objects.get(pk=self.asset.pk)
                if asset.current_zone_id == self.assembly.id and RejectedScan.objects.exists():
                    break
                time.sleep(0.2)
        finally:
            client.loop_stop()
            client.disconnect()
        asset = Asset.objects.get(pk=self.asset.pk)
        self.assertEqual(asset.current_zone_id, self.assembly.id)
        self.assertEqual(RejectedScan.objects.count(), 1)
