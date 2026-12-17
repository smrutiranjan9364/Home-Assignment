"""Shared fixtures for the tracking test suite."""

import io
import secrets
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from tracking.models import (
    Asset,
    Reader,
    Zone,
)
from tracking.services.ingestion import ingest_scan

PASSWORD = "Development-test-pass-934!"
# Throwaway broker credentials, random per run, so no credential-looking literal lives in the repo.
MQTT_TEST_USER = "u" + secrets.token_hex(4)
MQTT_TEST_SECRET = secrets.token_hex(12)


class FixtureMixin:
    def seed(self):
        with patch.dict("os.environ", {"DEMO_PASSWORD": PASSWORD}):
            call_command("seed_demo", stdout=io.StringIO())
        self.stores = Zone.objects.get(name="Stores")
        self.assembly = Zone.objects.get(name="Assembly")
        self.dispatch = Zone.objects.get(name="Dispatch")
        self.asset = Asset.objects.get(tag_id="TAG-0001")
        self.reader = Reader.objects.get(reader_id="RDR-STORES")
        self.now = timezone.now()

    def client_for(self, username):
        c = APIClient()
        c.force_authenticate(User.objects.get(username=username))
        return c

    def scan(self, reader="RDR-STORES", timestamp=None):
        return ingest_scan(
            {
                "reader_id": reader,
                "tag_id": self.asset.tag_id,
                "rssi": -50,
                "ts": (timestamp or self.now).isoformat(),
            },
            reader,
        )
