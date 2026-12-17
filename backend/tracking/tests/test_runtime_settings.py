import os
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from tracking.models import (
    Asset,
    AuditLog,
    Profile,
)
from tracking.tests.base import FixtureMixin


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RuntimeSettingsTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def test_threshold_defaults_to_environment_value(self):
        res = self.client_for("viewer").get("/api/settings/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["unseen_seconds"], res.json()["default_unseen_seconds"])

    def test_admin_changes_threshold_and_alerts_follow(self):
        asset = Asset.objects.get(tag_id="TAG-0001")
        Asset.objects.filter(pk=asset.pk).update(last_seen=timezone.now() - timedelta(minutes=2))
        admin = self.client_for("plantadmin")
        self.assertFalse(admin.get(f"/api/assets/{asset.pk}/").json()["unseen"])
        res = admin.put("/api/settings/", {"unseen_seconds": 60}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(admin.get(f"/api/assets/{asset.pk}/").json()["unseen"])
        listed = admin.get("/api/assets/?unseen=true&page_size=100").json()["results"]
        self.assertIn(asset.pk, [a["id"] for a in listed])
        entry = AuditLog.objects.filter(action="settings.update").first()
        self.assertEqual(entry.after["unseen_seconds"], 60)

    def test_only_infrastructure_managers_can_change_it(self):
        for who in ["manager", "operator", "viewer"]:
            res = self.client_for(who).put("/api/settings/", {"unseen_seconds": 60}, format="json")
            self.assertEqual(res.status_code, 403, who)

    def test_threshold_is_validated(self):
        admin = self.client_for("superadmin")
        for bad in [0, 29, -5, 10**9, "60", 60.5, True, None]:
            res = admin.put("/api/settings/", {"unseen_seconds": bad}, format="json")
            self.assertEqual(res.status_code, 400, repr(bad))


class ReportScheduleTests(TestCase):
    def test_daily_report_is_scheduled_for_0005_utc_by_default(self):
        from django.conf import settings

        schedule = settings.CELERY_BEAT_SCHEDULE["daily-movement-report"]["schedule"]
        self.assertEqual(schedule.hour, {0})
        self.assertEqual(schedule.minute, {5})


class DemoPasswordRotationTests(TestCase):
    def seeded(self, **env):

        with patch.dict(os.environ, {"DEMO_PASSWORD": "First-Pass-2026x!", **env}):
            call_command("seed_demo", verbosity=0)

    def test_password_not_changed_without_flag(self):
        self.seeded()
        self.seeded(DEMO_PASSWORD="Second-Pass-2026x!")
        user = User.objects.get(username="viewer")
        self.assertTrue(user.check_password("First-Pass-2026x!"))

    def test_flag_rotates_passwords_and_unlocks(self):
        self.seeded()
        profile = Profile.objects.get(user__username="viewer")
        profile.failed_logins, profile.locked_at = 5, timezone.now()
        profile.save()
        self.seeded(DEMO_PASSWORD="Second-Pass-2026x!", RESET_DEMO_PASSWORDS="true")
        user = User.objects.get(username="viewer")
        self.assertTrue(user.check_password("Second-Pass-2026x!"))
        profile.refresh_from_db()
        self.assertEqual((profile.failed_logins, profile.locked_at), (0, None))
