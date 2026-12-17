from datetime import timedelta
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from tracking.models import (
    Asset,
    AuditLog,
    Profile,
)
from tracking.realtime.consumers import DashboardConsumer
from tracking.tests.base import PASSWORD, FixtureMixin


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class HardeningTests(FixtureMixin, TestCase):
    """Regression tests for the QA findings (lockout expiry, throttling, token expiry, audit IP...)."""

    def setUp(self):
        self.seed()

    def login(self, username="viewer", password=PASSWORD, **extra):
        return APIClient().post(
            "/api/login/", {"username": username, "password": password}, format="json", **extra
        )

    def test_lockout_blocks_then_expires(self):
        for _ in range(5):
            self.assertEqual(self.login(password="wrong").status_code, 401)
        self.assertEqual(self.login().status_code, 401)  # still locked with the right password
        profile = Profile.objects.get(user__username="viewer")
        self.assertTrue(profile.locked and profile.locked_at)
        profile.locked_at = timezone.now() - timedelta(seconds=901)
        profile.save()
        self.assertEqual(self.login().status_code, 200)
        profile.refresh_from_db()
        self.assertFalse(profile.locked)
        self.assertEqual(profile.failed_logins, 0)

    def test_bad_logins_while_locked_do_not_extend_the_lock(self):
        for _ in range(5):
            self.login(password="wrong")
        first = Profile.objects.get(user__username="viewer").locked_at
        self.login(password="wrong")
        self.assertEqual(Profile.objects.get(user__username="viewer").locked_at, first)

    def test_admin_unlock_clears_lock_time(self):
        for _ in range(5):
            self.login(password="wrong")
        target = User.objects.get(username="viewer")
        res = self.client_for("superadmin").post(
            f"/api/users/{target.pk}/controls/", {"action": "unlock"}, format="json"
        )
        self.assertEqual(res.status_code, 200)
        profile = Profile.objects.get(user=target)
        self.assertFalse(profile.locked)
        self.assertIsNone(profile.locked_at)

    def test_login_is_throttled_per_client(self):
        from django.core.cache import cache
        from rest_framework.throttling import ScopedRateThrottle

        cache.clear()
        with patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"login": "3/min"}):
            codes = [self.login(username="nobody", password="x").status_code for _ in range(5)]
        cache.clear()
        self.assertEqual(codes[:3], [401, 401, 401])
        self.assertEqual(codes[3:], [429, 429])

    def test_expired_token_is_rejected_and_deleted(self):
        token = Token.objects.create(user=User.objects.get(username="viewer"))
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.assertEqual(c.get("/api/me/").status_code, 200)
        Token.objects.filter(pk=token.pk).update(created=timezone.now() - timedelta(hours=13))
        res = c.get("/api/me/")
        self.assertEqual(res.status_code, 401)
        self.assertFalse(Token.objects.filter(pk=token.pk).exists())

    def test_forced_reset_rejects_same_password(self):
        user = User.objects.get(username="viewer")
        c = self.client_for("viewer")
        res = c.post(
            "/api/me/", {"current_password": PASSWORD, "password": PASSWORD}, format="json"
        )
        self.assertEqual(res.status_code, 400)
        self.assertTrue(user.check_password(PASSWORD))

    def test_acknowledge_twice_is_refused(self):
        asset = Asset.objects.get(tag_id="TAG-0050")  # seeded unseen
        c = self.client_for("superadmin")
        self.assertEqual(c.post(f"/api/assets/{asset.pk}/acknowledge/").status_code, 200)
        self.assertEqual(c.post(f"/api/assets/{asset.pk}/acknowledge/").status_code, 400)

    def test_tag_id_charset(self):
        c = self.client_for("superadmin")
        body = {"name": "n", "category": "c", "current_zone": self.stores.pk}
        for bad in ["TAG WITH SPACE", "a/b", "x?y", "../etc", "-leading", "é"]:
            res = c.post("/api/assets/", {**body, "tag_id": bad}, format="json")
            self.assertEqual(res.status_code, 400, bad)
        for good in ["TAG-9001", "e2801160:6000", "A_b.c-1"]:
            res = c.post("/api/assets/", {**body, "tag_id": good}, format="json")
            self.assertEqual(res.status_code, 201, good)

    def test_audit_ip_uses_forwarded_header_only_through_trusted_proxies(self):
        def ip_for(num_proxies):
            from django.conf import settings

            rf = {**settings.REST_FRAMEWORK, "NUM_PROXIES": num_proxies}
            AuditLog.objects.all().delete()
            with override_settings(REST_FRAMEWORK=rf):
                self.login(username="nobody", password="x", HTTP_X_FORWARDED_FOR="203.0.113.7")
            return AuditLog.objects.filter(action="login.failed").first().ip

        self.assertEqual(ip_for(0), "127.0.0.1")  # header ignored: cannot be spoofed
        self.assertEqual(ip_for(1), "203.0.113.7")

    def test_api_is_json_only_when_debug_is_off(self):
        from rest_framework.renderers import BrowsableAPIRenderer
        from rest_framework.settings import api_settings

        self.assertNotIn(BrowsableAPIRenderer, api_settings.DEFAULT_RENDERER_CLASSES)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SessionCookieTests(FixtureMixin, TestCase):
    """The browser app authenticates with an HttpOnly cookie instead of a script-readable token."""

    def setUp(self):
        self.seed()

    def sign_in(self, username="superadmin"):
        c = APIClient()
        res = c.post("/api/login/", {"username": username, "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200)
        return c, res

    def test_login_sets_httponly_strict_cookie(self):
        _, res = self.sign_in()
        cookie = res.cookies["trackpoint_session"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        self.assertEqual(cookie.value, res.json()["token"])

    def test_cookie_authenticates_reads_without_header(self):
        c, _ = self.sign_in()  # the client keeps the cookie like a browser
        self.assertEqual(c.get("/api/me/").status_code, 200)

    def test_cookie_writes_need_the_custom_header(self):
        c, _ = self.sign_in()
        body = {"name": "n", "tag_id": "CK-1", "category": "c", "current_zone": self.stores.pk}
        self.assertEqual(c.post("/api/assets/", body, format="json").status_code, 403)
        ok = c.post("/api/assets/", body, format="json", HTTP_X_REQUESTED_WITH="TrackPoint")
        self.assertEqual(ok.status_code, 201)

    def test_header_token_clients_do_not_need_the_custom_header(self):
        token = Token.objects.create(user=User.objects.get(username="superadmin"))
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        body = {"name": "n", "tag_id": "CK-2", "category": "c", "current_zone": self.stores.pk}
        self.assertEqual(c.post("/api/assets/", body, format="json").status_code, 201)

    def test_logout_clears_cookie_and_revokes_token(self):
        c, res = self.sign_in()
        out = c.post("/api/logout/", HTTP_X_REQUESTED_WITH="TrackPoint")
        self.assertEqual(out.status_code, 204)
        self.assertEqual(out.cookies["trackpoint_session"].value, "")
        self.assertFalse(Token.objects.filter(key=res.json()["token"]).exists())

    def test_expired_cookie_session_is_rejected(self):
        c, res = self.sign_in()
        Token.objects.filter(key=res.json()["token"]).update(
            created=timezone.now() - timedelta(hours=13)
        )
        self.assertEqual(c.get("/api/me/").status_code, 401)

    def test_websocket_authenticates_from_cookie(self):
        key = Token.objects.create(user=User.objects.get(username="manager")).key

        async def scenario():
            socket = WebsocketCommunicator(
                DashboardConsumer.as_asgi(),
                "/ws/dashboard/",
                headers=[(b"cookie", f"trackpoint_session={key}".encode())],
            )
            connected, _ = await socket.connect()
            self.assertTrue(connected)
            self.assertEqual((await socket.receive_json_from())["type"], "ready")
            await socket.disconnect()

        async_to_sync(scenario)()
