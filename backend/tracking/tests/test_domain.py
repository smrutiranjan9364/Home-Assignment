from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from tracking.models import (
    Asset,
    Movement,
    Reader,
    Role,
    ScanEvent,
    Zone,
)
from tracking.services.ingestion import ingest_heartbeat, ingest_scan
from tracking.tests.base import FixtureMixin


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DomainTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def test_duplicate_suppressed_and_presence_updated(self):
        self.assertEqual(self.scan(), "accepted")
        self.assertEqual(self.scan(timestamp=self.now + timedelta(seconds=2)), "duplicate")
        self.assertEqual(ScanEvent.objects.count(), 1)
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.last_seen, self.now + timedelta(seconds=2))
        self.assertEqual(self.scan(timestamp=self.now + timedelta(seconds=11)), "accepted")
        self.assertEqual(ScanEvent.objects.count(), 2)

    def test_movement_only_on_zone_change(self):
        self.scan()
        self.scan("RDR-ASSEMBLY", self.now + timedelta(seconds=1))
        self.scan("RDR-ASSEMBLY", self.now + timedelta(seconds=15))
        move = Movement.objects.get()
        self.assertEqual((move.from_zone_id, move.to_zone_id), (self.stores.id, self.assembly.id))

    def test_stale_scan_does_not_rewind_location(self):
        self.scan("RDR-ASSEMBLY")
        self.assertEqual(self.scan(timestamp=self.now - timedelta(seconds=1)), "stale")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.current_zone_id, self.assembly.id)

    def test_invalid_events(self):
        with self.assertRaises(ValueError):
            self.scan(timestamp=self.now + timedelta(minutes=1))
        with self.assertRaises(ValueError):
            ingest_scan(
                {
                    "reader_id": "RDR-STORES",
                    "tag_id": self.asset.tag_id,
                    "rssi": float("nan"),
                    "ts": self.now.isoformat(),
                }
            )
        with self.assertRaises(ValueError):
            ingest_scan({"reader_id": "RDR-STORES"}, "RDR-ASSEMBLY")
        self.assertEqual(ScanEvent.objects.count(), 0)

    def test_heartbeat_online_expiry(self):
        ingest_heartbeat(
            {"reader_id": self.reader.reader_id, "ts": self.now.isoformat()},
            self.reader.reader_id,
        )
        self.reader.refresh_from_db()
        self.assertTrue(self.reader.online)
        with patch(
            "tracking.models.timezone.now",
            return_value=self.now + timedelta(seconds=91),
        ):
            self.assertFalse(self.reader.online)

    def test_unseen_threshold_and_inactive(self):
        self.asset.last_seen = self.now - timedelta(minutes=11)
        self.assertTrue(self.asset.unseen)
        self.asset.active = False
        self.assertFalse(self.asset.unseen)

    def test_seed_renames_legacy_shop_floor_data_once(self):
        Zone.objects.filter(name="Assembly").update(name="Shop Floor")
        Reader.objects.filter(reader_id="RDR-ASSEMBLY").update(reader_id="RDR-SHOP")
        self.seed()
        self.assertEqual(Zone.objects.filter(name="Shop Floor").count(), 0)
        self.assertEqual(Zone.objects.filter(name="Assembly").count(), 1)
        self.assertEqual(Reader.objects.get(reader_id="RDR-ASSEMBLY").zone.name, "Assembly")
        self.assertEqual(Reader.objects.count(), 3)

    def test_seed_is_idempotent(self):
        self.seed()
        self.assertEqual(Asset.objects.count(), 50)
        self.assertEqual(User.objects.count(), 5)
        self.assertEqual(Role.objects.count(), 5)


class RecentMovementTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def test_feed_is_scoped_and_newest_first(self):
        self.scan("RDR-STORES", self.now - timedelta(seconds=30))
        self.scan("RDR-ASSEMBLY", self.now - timedelta(seconds=10))
        rows = self.client_for("superadmin").get("/api/zones/recent/").json()
        self.assertEqual(rows[0]["to_zone"], "Assembly")
        # Operator sees Assembly only: movements that touch Stores stay hidden.
        self.assertEqual(self.client_for("operator").get("/api/zones/recent/").json(), [])
