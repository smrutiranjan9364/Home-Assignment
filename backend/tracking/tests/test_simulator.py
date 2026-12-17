from unittest.mock import patch

from django.test import TestCase, override_settings

from tracking.services.ingestion import ingest_scan
from tracking.tests.base import MQTT_TEST_SECRET, MQTT_TEST_USER, FixtureMixin


class SimulatorEndpointTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()
        self.client = self.client_for("superadmin")

    def post(self, **body):
        return self.client.post("/api/simulator/scan/", body, format="json")

    def test_disabled_by_default(self):
        self.assertEqual(self.post(reader_id="RDR-ASSEMBLY", tag_id="TAG-0001").status_code, 404)

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_valid_scan_is_published_to_the_reader_topic(self):
        with patch("paho.mqtt.publish.single") as single:
            res = self.post(reader_id="RDR-ASSEMBLY", tag_id="TAG-0001", rssi=-42)
        self.assertEqual(res.status_code, 202)
        self.assertEqual(single.call_args.args[0], "factory/RDR-ASSEMBLY/scans")
        self.assertIn('"tag_id": "TAG-0001"', single.call_args.args[1])

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_valid_scan_checks_reader_and_tag(self):
        with patch("paho.mqtt.publish.single") as single:
            self.assertEqual(self.post(reader_id="NOPE", tag_id="TAG-0001").status_code, 400)
            self.assertEqual(self.post(reader_id="RDR-ASSEMBLY", tag_id="NOPE").status_code, 400)
            self.assertEqual(
                self.post(reader_id="RDR-ASSEMBLY", tag_id="TAG-0001", fault="bogus").status_code,
                400,
            )
        single.assert_not_called()

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_every_fault_is_refused_by_ingestion(self):
        from tracking.api.views.simulator import SIM_FAULTS

        for fault in SIM_FAULTS:
            with patch("paho.mqtt.publish.single") as single:
                self.assertEqual(
                    self.post(fault=fault, tag_id="TAG-0001", reader_id="RDR-STORES").status_code,
                    202,
                )
            topic, payload = single.call_args.args[:2]
            rid = topic.split("/")[1]
            with self.assertRaises(Exception, msg=fault):
                import json

                ingest_scan(json.loads(payload), rid)

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_requires_infrastructure_permission(self):
        res = self.client_for("viewer").post(
            "/api/simulator/scan/",
            {"reader_id": "RDR-ASSEMBLY", "tag_id": "TAG-0001"},
            format="json",
        )
        self.assertEqual(res.status_code, 403)

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_settings_report_whether_controls_exist(self):
        self.assertTrue(self.client.get("/api/settings/").json()["simulator_controls"])


class SimulatorBrokerDownTests(FixtureMixin, TestCase):
    @override_settings(SIMULATOR_CONTROLS=True)
    def test_unreachable_broker_is_a_503_not_a_crash(self):
        self.seed()
        with patch("paho.mqtt.publish.single", side_effect=ConnectionRefusedError):
            res = self.client_for("superadmin").post(
                "/api/simulator/scan/",
                {"reader_id": "RDR-ASSEMBLY", "tag_id": "TAG-0001"},
                format="json",
            )
        self.assertEqual(res.status_code, 503)


class SimulatorBrokerAuthTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    @override_settings(
        SIMULATOR_CONTROLS=True, MQTT_USERNAME=MQTT_TEST_USER, MQTT_PASSWORD=MQTT_TEST_SECRET
    )
    def test_published_scan_carries_broker_credentials(self):
        client = self.client_for("superadmin")
        with patch("paho.mqtt.publish.single") as single:
            res = client.post(
                "/api/simulator/scan/",
                {"reader_id": "RDR-ASSEMBLY", "tag_id": "TAG-0001"},
                format="json",
            )
        self.assertEqual(res.status_code, 202)
        self.assertEqual(
            single.call_args.kwargs["auth"],
            {"username": MQTT_TEST_USER, "password": MQTT_TEST_SECRET},
        )
