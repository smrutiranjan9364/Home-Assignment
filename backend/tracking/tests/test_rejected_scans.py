from unittest.mock import patch

from django.test import TestCase

from tracking.models import (
    Asset,
    Reader,
)
from tracking.services.ingestion import ingest_scan
from tracking.tests.base import FixtureMixin


class RejectedScanTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def reject(self, topic, payload, exc):
        from tracking.services.ingestion import record_rejection

        return record_rejection(topic, payload, exc)

    def test_reasons_are_readable(self):
        import json

        row = self.reject(
            "factory/RDR-STORES/scans",
            b'{"reader_id": "RDR-STORES", "tag_id": "TAG-0001", "rssi": 999}',
            ValueError("Invalid RSSI"),
        )
        self.assertEqual(
            (row.reason, row.tag_id, row.reader_id), ("Invalid RSSI", "TAG-0001", "RDR-STORES")
        )
        self.assertEqual(
            self.reject("factory/X/scans", b"{nope", json.JSONDecodeError("x", "y", 0)).reason,
            "Malformed JSON",
        )
        self.assertEqual(
            self.reject("factory/X/scans", b"{}", Reader.DoesNotExist()).reason, "Unknown reader"
        )
        self.assertEqual(
            self.reject("factory/X/scans", b"{}", Asset.DoesNotExist()).reason,
            "Unknown or inactive tag",
        )

    def test_real_bad_events_are_recorded_by_the_consumer_path(self):
        # What the consumer does: ingest raises, then the message is recorded.
        try:
            ingest_scan(
                {
                    "reader_id": "RDR-STORES",
                    "tag_id": "TAG-0001",
                    "rssi": 999,
                    "ts": self.now.isoformat(),
                },
                "RDR-STORES",
            )
        except ValueError as exc:
            row = self.reject("factory/RDR-STORES/scans", b"{}", exc)
        self.assertEqual(row.reason, "Invalid RSSI")

    def test_only_infrastructure_managers_can_list(self):
        self.reject("factory/RDR-STORES/scans", b"{}", ValueError("Invalid RSSI"))
        res = self.client_for("superadmin").get("/api/rejected-scans/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()[0]["reason"], "Invalid RSSI")
        self.assertEqual(self.client_for("viewer").get("/api/rejected-scans/").status_code, 403)
        self.assertEqual(self.client_for("manager").get("/api/rejected-scans/").status_code, 403)

    def test_history_is_capped(self):
        from tracking.models import RejectedScan

        with patch("tracking.services.ingestion.KEEP_REJECTED", 5):
            for i in range(8):
                self.reject("factory/X/scans", b"{}", ValueError(f"n{i}"))
        self.assertEqual(RejectedScan.objects.count(), 5)
