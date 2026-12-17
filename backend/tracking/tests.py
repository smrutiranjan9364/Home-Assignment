import csv
import io
import os
import tempfile
from datetime import timedelta
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.response import Response
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.views import APIView

from .consumers import DashboardConsumer
from .models import (
    Asset,
    AuditLog,
    Movement,
    Profile,
    Reader,
    Report,
    Role,
    ScanEvent,
    Zone,
)
from .services import ingest_heartbeat, ingest_scan
from .tasks import daily_report

PASSWORD = "Development-test-pass-934!"


class FixtureMixin:
    def seed(self):
        with patch.dict("os.environ", {"DEMO_PASSWORD": PASSWORD}):
            call_command("seed_demo", stdout=io.StringIO())
        self.stores = Zone.objects.get(name="Stores")
        self.shop = Zone.objects.get(name="Shop Floor")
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
        self.scan("RDR-SHOP", self.now + timedelta(seconds=1))
        self.scan("RDR-SHOP", self.now + timedelta(seconds=15))
        move = Movement.objects.get()
        self.assertEqual((move.from_zone_id, move.to_zone_id), (self.stores.id, self.shop.id))

    def test_stale_scan_does_not_rewind_location(self):
        self.scan("RDR-SHOP")
        self.assertEqual(self.scan(timestamp=self.now - timedelta(seconds=1)), "stale")
        self.asset.refresh_from_db()
        self.assertEqual(self.asset.current_zone_id, self.shop.id)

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
            ingest_scan({"reader_id": "RDR-STORES"}, "RDR-SHOP")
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

    def test_seed_is_idempotent(self):
        self.seed()
        self.assertEqual(Asset.objects.count(), 50)
        self.assertEqual(User.objects.count(), 5)
        self.assertEqual(Role.objects.count(), 5)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ApiTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def test_five_role_permissions(self):
        expected = {
            "superadmin": 13,
            "plantadmin": 12,
            "manager": 7,
            "operator": 4,
            "viewer": 3,
        }
        for user, count in expected.items():
            response = self.client_for(user).get("/api/me/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.data["permissions"]), count)

    def test_authentication_required(self):
        self.assertEqual(APIClient().get("/api/assets/").status_code, 401)

    def test_viewer_cannot_create_and_denial_audited(self):
        result = self.client_for("viewer").post(
            "/api/assets/", {"name": "X", "tag_id": "X", "category": "Tools"}
        )
        self.assertEqual(result.status_code, 403)
        self.assertTrue(AuditLog.objects.filter(action="request.denied").exists())

    def test_manager_list_and_detail_scoped(self):
        client = self.client_for("manager")
        data = client.get("/api/assets/").data
        self.assertEqual(data["count"], 17)
        self.assertTrue(all(a["current_zone"] == self.stores.id for a in data["results"]))
        hidden = Asset.objects.get(tag_id="TAG-0002")
        self.assertEqual(client.get(f"/api/assets/{hidden.pk}/").status_code, 404)
        self.assertEqual(client.get(f"/api/assets/?zone={self.dispatch.pk}").data["count"], 0)

    def test_manager_create_requires_assigned_zone(self):
        client = self.client_for("manager")
        payload = {
            "name": "A",
            "tag_id": "NEW",
            "category": "Tools",
            "current_zone": self.dispatch.id,
        }
        self.assertEqual(client.post("/api/assets/", payload).status_code, 400)
        payload["current_zone"] = self.stores.id
        self.assertEqual(client.post("/api/assets/", payload).status_code, 201)
        self.assertTrue(AuditLog.objects.filter(action="asset.create").exists())

    def test_manager_cannot_deactivate(self):
        self.assertEqual(
            self.client_for("manager").post(f"/api/assets/{self.asset.pk}/deactivate/").status_code,
            403,
        )

    def test_operator_manual_move_and_scope(self):
        client = self.client_for("operator")
        asset = Asset.objects.get(tag_id="TAG-0002")
        self.assertEqual(
            client.post(
                f"/api/assets/{asset.id}/move/",
                {"zone": self.dispatch.id},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            client.post(f"/api/assets/{asset.id}/move/", {"zone": None}, format="json").status_code,
            200,
        )
        move = Movement.objects.get(asset=asset)
        self.assertEqual(move.actor.username, "operator")
        self.assertIsNone(move.to_zone)
        self.assertEqual(client.get(f"/api/assets/{asset.id}/").status_code, 200)
        self.assertEqual(
            self.client_for("manager").get(f"/api/assets/{asset.id}/").status_code, 404
        )
        response = client.post(
            f"/api/assets/{asset.id}/move/", {"zone": self.shop.id}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        asset.refresh_from_db()
        self.assertEqual(asset.current_zone_id, self.shop.id)
        self.assertIsNone(asset.custody_zone_id)

    def test_edit_cannot_bypass_movement_action(self):
        response = self.client_for("superadmin").patch(
            f"/api/assets/{self.asset.id}/",
            {"current_zone": self.shop.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_import_atomic_with_row_errors(self):
        file = SimpleUploadedFile(
            "assets.csv",
            b"name,tag_id,category\nValid,NEW1,Tools\nDuplicate,TAG-0001,Tools\n",
            content_type="text/csv",
        )
        response = self.client_for("plantadmin").post(
            "/api/assets/import/", {"file": file}, format="multipart"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Asset.objects.filter(tag_id="NEW1").exists())
        self.assertFalse(AuditLog.objects.filter(action="asset.create").exists())

    def test_import_success(self):
        file = SimpleUploadedFile(
            "assets.csv",
            b"name,tag_id,category\nValid,NEW1,Tools\n",
            content_type="text/csv",
        )
        response = self.client_for("plantadmin").post(
            "/api/assets/import/", {"file": file}, format="multipart"
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["created"], 1)

    def test_reports_hide_cross_zone_movements(self):
        Movement.objects.create(asset=self.asset, from_zone=self.stores, to_zone=self.dispatch)
        Movement.objects.create(asset=self.asset, from_zone=None, to_zone=self.stores)
        response = self.client_for("manager").get("/api/reports/download/")
        self.assertEqual(response.status_code, 200)
        text = response.content.decode()
        self.assertNotIn("Dispatch", text)
        self.assertEqual(len(list(csv.reader(io.StringIO(text)))), 2)
        self.assertEqual(self.client_for("operator").get("/api/reports/download/").status_code, 403)

    def test_daily_report_task_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(REPORT_ROOT=tmp):
            name = daily_report(timezone.localdate().isoformat())
            from pathlib import Path

            self.assertTrue((Path(tmp) / name).exists())
            self.assertEqual(Report.objects.count(), 1)

    def test_csv_formula_is_escaped(self):
        self.asset.name = '=HYPERLINK("evil")'
        self.asset.save()
        Movement.objects.create(asset=self.asset, to_zone=self.stores)
        result = self.client_for("viewer").get("/api/reports/download/")
        row = list(csv.reader(io.StringIO(result.content.decode())))[1]
        self.assertTrue(row[1].startswith("'="))

    def test_custom_role_immediately_changes_access(self):
        client = self.client_for("superadmin")
        result = client.post(
            "/api/roles/",
            {"name": "Auditor", "scope": "all", "permissions": ["audit.view"]},
            format="json",
        )
        self.assertEqual(result.status_code, 201)
        user = User.objects.get(username="viewer")
        user.profile.role_id = result.data["id"]
        user.profile.save()
        viewer = self.client_for("viewer")
        self.assertEqual(viewer.get("/api/audit/").status_code, 200)
        self.assertEqual(viewer.get("/api/assets/").status_code, 403)

    def test_plant_admin_cannot_assign_or_edit_super_admin(self):
        client = self.client_for("plantadmin")
        superuser = User.objects.get(username="superadmin")
        self.assertEqual(
            client.patch(
                f"/api/users/{superuser.id}/", {"is_active": False}, format="json"
            ).status_code,
            403,
        )
        result = client.post(
            "/api/users/",
            {
                "username": "bad",
                "password": PASSWORD,
                "role": superuser.profile.role_id,
                "zones": [],
            },
            format="json",
        )
        self.assertEqual(result.status_code, 403)
        self.assertEqual(client.post("/api/roles/", {}).status_code, 403)

    def test_account_locks_after_five_failed_logins(self):
        client = APIClient()
        for _ in range(5):
            self.assertEqual(
                client.post("/api/login/", {"username": "viewer", "password": "wrong"}).status_code,
                401,
            )
        self.assertTrue(Profile.objects.get(user__username="viewer").locked)
        self.assertEqual(
            client.post("/api/login/", {"username": "viewer", "password": PASSWORD}).status_code,
            401,
        )

    def test_password_reset_blocks_data_until_changed(self):
        user = User.objects.get(username="viewer")
        user.profile.must_reset_password = True
        user.profile.save()
        client = APIClient()
        response = client.post("/api/login/", {"username": "viewer", "password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        client.credentials(HTTP_AUTHORIZATION="Token " + response.data["token"])
        self.assertEqual(client.get("/api/me/").status_code, 200)
        self.assertEqual(client.get("/api/assets/").status_code, 403)
        result = client.post(
            "/api/me/",
            {"current_password": PASSWORD, "password": "Updated-long-password-591!"},
        )
        self.assertEqual(result.status_code, 200)
        client.credentials(HTTP_AUTHORIZATION="Token " + result.data["token"])
        self.assertEqual(client.get("/api/assets/").status_code, 200)

    def test_undefined_endpoint_permission_denies(self):
        class UndefinedView(APIView):
            def get(self, request):
                return Response({"should": "never happen"})

        from rest_framework.test import force_authenticate

        request = APIRequestFactory().get("/undefined/")
        force_authenticate(request, User.objects.get(username="superadmin"))
        self.assertEqual(UndefinedView.as_view()(request).status_code, 403)

    def test_alert_acknowledgment_and_scope(self):
        alert = Asset.objects.get(tag_id="TAG-0049")
        response = self.client_for("manager").post(f"/api/assets/{alert.id}/acknowledge/")
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.data["alert_acknowledged_at"])

    def test_malformed_filters_return_400(self):
        client = self.client_for("viewer")
        self.assertEqual(client.get("/api/assets/?zone=invalid").status_code, 400)
        self.assertEqual(client.get("/api/reports/download/?day=invalid").status_code, 400)


@override_settings(
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}},
)
class SocketTests(FixtureMixin, TransactionTestCase):
    def setUp(self):
        self.seed()

    def test_socket_zone_scope_and_revocation(self):
        key = Token.objects.create(user=User.objects.get(username="manager")).key

        async def scenario():
            socket = WebsocketCommunicator(DashboardConsumer.as_asgi(), "/ws/dashboard/")
            connected, _ = await socket.connect()
            self.assertTrue(connected)
            await socket.send_json_to({"token": key})
            self.assertEqual((await socket.receive_json_from())["type"], "ready")
            layer = get_channel_layer()
            await layer.group_send(
                f"zone_{self.dispatch.id}",
                {"type": "refresh", "scope": f"zone_{self.dispatch.id}"},
            )
            self.assertTrue(await socket.receive_nothing(timeout=0.05))
            await layer.group_send(
                f"zone_{self.stores.id}",
                {"type": "refresh", "scope": f"zone_{self.stores.id}"},
            )
            self.assertEqual(await socket.receive_json_from(), {"type": "refresh"})
            from channels.db import database_sync_to_async

            await database_sync_to_async(lambda: Token.objects.filter(key=key).delete())()
            await socket.send_json_to({"type": "ping"})
            self.assertEqual((await socket.receive_output())["code"], 4403)
            await socket.disconnect()

        async_to_sync(scenario)()

    def test_socket_rejects_invalid_token(self):
        async def scenario():
            socket = WebsocketCommunicator(DashboardConsumer.as_asgi(), "/ws/dashboard/")
            await socket.connect()
            await socket.send_json_to({"token": "x" * 40})
            self.assertEqual((await socket.receive_output())["code"], 4403)
            await socket.disconnect()

        async_to_sync(scenario)()


class BonusEndpointTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()
        self.client = APIClient()

    def login(self, username):
        token = Token.objects.get_or_create(user=User.objects.get(username=username))[0]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_hourly_chart_is_zone_scoped(self):
        asset = Asset.objects.first()
        stores, dispatch = Zone.objects.get(name="Stores"), Zone.objects.get(name="Dispatch")
        Movement.objects.create(asset=asset, from_zone=None, to_zone=stores)
        Movement.objects.create(asset=asset, from_zone=None, to_zone=dispatch)
        self.login("manager")
        data = self.client.get("/api/zones/hourly/").json()
        self.assertEqual([s["name"] for s in data["series"]], ["Stores"])
        self.assertEqual(sum(data["series"][0]["data"]), 1)
        self.assertEqual(len(data["hours"]), 24)

    def test_label_pdf(self):
        self.login("superadmin")
        asset = Asset.objects.first()
        response = self.client.get(f"/api/assets/{asset.pk}/label/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))


class PaginationTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()
        self.client = self.client_for("superadmin")

    def test_page_size_and_metadata(self):
        data = self.client.get("/api/assets/?page_size=10&page=2").json()
        self.assertEqual(len(data["results"]), 10)
        self.assertEqual((data["page"], data["page_size"]), (2, 10))
        self.assertEqual(data["total_pages"], 5)

    def test_page_size_is_capped_and_out_of_range_falls_back(self):
        data = self.client.get("/api/assets/?page_size=1000").json()
        self.assertEqual(data["page_size"], 100)
        last = self.client.get("/api/assets/?page_size=10&page=99").json()
        self.assertEqual(last["page"], last["total_pages"])

    def test_sorting_is_whitelisted(self):
        names = [a["name"] for a in self.client.get("/api/assets/?ordering=-name").json()["results"]]
        self.assertEqual(names, sorted(names, reverse=True))
        self.assertEqual(self.client.get("/api/assets/?ordering=password").status_code, 200)


class UserDirectoryTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()
        self.client = self.client_for("superadmin")

    def test_search_role_status_filters(self):
        found = self.client.get("/api/users/?search=manag").json()
        self.assertEqual([u["username"] for u in found["results"]], ["manager"])
        role = Role.objects.get(name="Operator").pk
        self.assertEqual(self.client.get(f"/api/users/?role={role}").json()["count"], 1)
        Profile.objects.filter(user__username="viewer").update(locked=True)
        self.assertEqual(self.client.get("/api/users/?status=locked").json()["count"], 1)
        self.assertEqual(self.client.get("/api/users/?status=active").json()["count"], 4)

    def test_summary_requires_permission(self):
        summary = self.client.get("/api/users/summary/").json()
        self.assertEqual(summary["total"], 5)
        self.assertEqual(self.client_for("viewer").get("/api/users/summary/").status_code, 403)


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


class HardeningSocketTests(FixtureMixin, TransactionTestCase):
    def setUp(self):
        self.seed()

    def test_malformed_frames_close_cleanly(self):
        async def scenario():
            for frame in ["not-json", "x" * 5000]:
                socket = WebsocketCommunicator(DashboardConsumer.as_asgi(), "/ws/dashboard/")
                await socket.connect()
                await socket.send_to(text_data=frame)
                self.assertEqual((await socket.receive_output())["code"], 4400)
                await socket.disconnect()

        async_to_sync(scenario)()

    def test_expired_token_cannot_open_a_socket(self):
        token = Token.objects.create(user=User.objects.get(username="manager"))
        Token.objects.filter(pk=token.pk).update(created=timezone.now() - timedelta(hours=13))

        async def scenario():
            socket = WebsocketCommunicator(DashboardConsumer.as_asgi(), "/ws/dashboard/")
            await socket.connect()
            await socket.send_json_to({"token": token.key})
            self.assertEqual((await socket.receive_output())["code"], 4403)
            await socket.disconnect()

        async_to_sync(scenario)()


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
        from django.core.management import call_command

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


class RejectedScanTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def reject(self, topic, payload, exc):
        from .services import record_rejection

        return record_rejection(topic, payload, exc)

    def test_reasons_are_readable(self):
        import json

        row = self.reject(
            "factory/RDR-STORES/scans",
            b'{"reader_id": "RDR-STORES", "tag_id": "TAG-0001", "rssi": 999}',
            ValueError("Invalid RSSI"),
        )
        self.assertEqual((row.reason, row.tag_id, row.reader_id), ("Invalid RSSI", "TAG-0001", "RDR-STORES"))
        self.assertEqual(self.reject("factory/X/scans", b"{nope", json.JSONDecodeError("x", "y", 0)).reason, "Malformed JSON")
        self.assertEqual(self.reject("factory/X/scans", b"{}", Reader.DoesNotExist()).reason, "Unknown reader")
        self.assertEqual(self.reject("factory/X/scans", b"{}", Asset.DoesNotExist()).reason, "Unknown or inactive tag")

    def test_real_bad_events_are_recorded_by_the_consumer_path(self):
        # What the consumer does: ingest raises, then the message is recorded.
        try:
            ingest_scan(
                {"reader_id": "RDR-STORES", "tag_id": "TAG-0001", "rssi": 999, "ts": self.now.isoformat()},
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
        from .models import RejectedScan

        with patch("tracking.services.KEEP_REJECTED", 5):
            for i in range(8):
                self.reject("factory/X/scans", b"{}", ValueError(f"n{i}"))
        self.assertEqual(RejectedScan.objects.count(), 5)


class SimulatorEndpointTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()
        self.client = self.client_for("superadmin")

    def post(self, **body):
        return self.client.post("/api/simulator/scan/", body, format="json")

    def test_disabled_by_default(self):
        self.assertEqual(self.post(reader_id="RDR-SHOP", tag_id="TAG-0001").status_code, 404)

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_valid_scan_is_published_to_the_reader_topic(self):
        with patch("paho.mqtt.publish.single") as single:
            res = self.post(reader_id="RDR-SHOP", tag_id="TAG-0001", rssi=-42)
        self.assertEqual(res.status_code, 202)
        self.assertEqual(single.call_args.args[0], "factory/RDR-SHOP/scans")
        self.assertIn('"tag_id": "TAG-0001"', single.call_args.args[1])

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_valid_scan_checks_reader_and_tag(self):
        with patch("paho.mqtt.publish.single") as single:
            self.assertEqual(self.post(reader_id="NOPE", tag_id="TAG-0001").status_code, 400)
            self.assertEqual(self.post(reader_id="RDR-SHOP", tag_id="NOPE").status_code, 400)
            self.assertEqual(self.post(reader_id="RDR-SHOP", tag_id="TAG-0001", fault="bogus").status_code, 400)
        single.assert_not_called()

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_every_fault_is_refused_by_ingestion(self):
        from .views.simulator import SIM_FAULTS

        for fault in SIM_FAULTS:
            with patch("paho.mqtt.publish.single") as single:
                self.assertEqual(self.post(fault=fault, tag_id="TAG-0001", reader_id="RDR-STORES").status_code, 202)
            topic, payload = single.call_args.args[:2]
            rid = topic.split("/")[1]
            with self.assertRaises(Exception, msg=fault):
                import json

                ingest_scan(json.loads(payload), rid)

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_requires_infrastructure_permission(self):
        res = self.client_for("viewer").post(
            "/api/simulator/scan/", {"reader_id": "RDR-SHOP", "tag_id": "TAG-0001"}, format="json"
        )
        self.assertEqual(res.status_code, 403)

    @override_settings(SIMULATOR_CONTROLS=True)
    def test_settings_report_whether_controls_exist(self):
        self.assertTrue(self.client.get("/api/settings/").json()["simulator_controls"])


class RecentMovementTests(FixtureMixin, TestCase):
    def setUp(self):
        self.seed()

    def test_feed_is_scoped_and_newest_first(self):
        self.scan("RDR-STORES", self.now - timedelta(seconds=30))
        self.scan("RDR-SHOP", self.now - timedelta(seconds=10))
        rows = self.client_for("superadmin").get("/api/zones/recent/").json()
        self.assertEqual(rows[0]["to_zone"], "Shop Floor")
        # Operator sees Shop Floor only: movements that touch Stores stay hidden.
        self.assertEqual(self.client_for("operator").get("/api/zones/recent/").json(), [])


class SimulatorBrokerDownTests(FixtureMixin, TestCase):
    @override_settings(SIMULATOR_CONTROLS=True)
    def test_unreachable_broker_is_a_503_not_a_crash(self):
        self.seed()
        with patch("paho.mqtt.publish.single", side_effect=ConnectionRefusedError):
            res = self.client_for("superadmin").post(
                "/api/simulator/scan/", {"reader_id": "RDR-SHOP", "tag_id": "TAG-0001"}, format="json"
            )
        self.assertEqual(res.status_code, 503)
