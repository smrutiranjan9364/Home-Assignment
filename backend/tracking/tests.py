import csv
import io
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
