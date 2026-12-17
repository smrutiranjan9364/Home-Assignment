from datetime import timedelta

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib.auth.models import User
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token

from tracking.realtime.consumers import DashboardConsumer
from tracking.tests.base import FixtureMixin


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


class ScanToSocketTests(FixtureMixin, TransactionTestCase):
    """The whole backend chain: a scan is ingested, committed, and a connected browser is told."""

    def setUp(self):
        self.seed()

    def test_ingested_scan_pushes_a_refresh_to_a_connected_dashboard(self):
        from channels.db import database_sync_to_async

        key = Token.objects.create(user=User.objects.get(username="manager")).key  # Stores only

        async def scenario():
            socket = WebsocketCommunicator(DashboardConsumer.as_asgi(), "/ws/dashboard/")
            await socket.connect()
            await socket.send_json_to({"token": key})
            self.assertEqual((await socket.receive_json_from())["type"], "ready")
            await database_sync_to_async(self.scan)("RDR-STORES", timezone.now())
            self.assertEqual(await socket.receive_json_from(timeout=2), {"type": "refresh"})
            await socket.disconnect()

        async_to_sync(scenario)()

    def test_a_rejected_scan_also_refreshes_so_the_rejected_list_updates(self):
        from channels.db import database_sync_to_async

        from tracking.services.mqtt_messages import process_message

        key = Token.objects.create(user=User.objects.get(username="superadmin")).key

        async def scenario():
            socket = WebsocketCommunicator(DashboardConsumer.as_asgi(), "/ws/dashboard/")
            await socket.connect()
            await socket.send_json_to({"token": key})
            await socket.receive_json_from()
            await database_sync_to_async(process_message)("factory/RDR-STORES/scans", b"{not json")
            self.assertEqual(await socket.receive_json_from(timeout=2), {"type": "refresh"})
            await socket.disconnect()

        async_to_sync(scenario)()
