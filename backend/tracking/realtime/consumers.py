import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from rest_framework.authtoken.models import Token

from tracking.api.authentication import cookie_from_headers, token_expired
from tracking.api.permissions import codes, zone_ids


@database_sync_to_async
def authorize(key):
    token = Token.objects.select_related("user__profile__role").filter(key=key).first()
    if not token or token_expired(token):
        return None
    user = token.user
    p = getattr(user, "profile", None)
    if (
        not p
        or not user.is_active
        or p.locked
        or p.must_reset_password
        or "dashboard.view" not in codes(user)
    ):
        return None
    ids = zone_ids(user)
    return ["scope_all"] if ids is None else [f"zone_{z}" for z in ids]


class DashboardConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.key = None
        self.groups_joined = []
        await self.accept()
        # Browser app: the HttpOnly session cookie is sent with the handshake (the Origin check has
        # already run). API clients without a cookie send {"token": ...} as their first message.
        key = cookie_from_headers(self.scope.get("headers"))
        if key:
            await self.authenticate(key)

    async def receive(self, text_data=None, bytes_data=None):
        # Reject oversized, binary and malformed frames with a clean close instead of an error.
        if text_data is None or len(text_data) > 2048:
            await self.close(code=4400)
            return
        try:
            content = json.loads(text_data)
        except ValueError:
            await self.close(code=4400)
            return
        await self.receive_json(content)

    async def receive_json(self, content):
        if not isinstance(content, dict):
            await self.close(code=4400)
            return
        key = content.get("token") if self.key is None else self.key
        if not isinstance(key, str) or len(key) != 40:
            await self.close(code=4401)
            return
        await self.authenticate(key)

    async def authenticate(self, key):
        groups = await authorize(key)
        if groups is None:
            await self.close(code=4403)
            return
        self.key = key
        for group in set(self.groups_joined) - set(groups):
            await self.channel_layer.group_discard(group, self.channel_name)
        for group in set(groups) - set(self.groups_joined):
            await self.channel_layer.group_add(group, self.channel_name)
        self.groups_joined = groups
        await self.send_json({"type": "ready"})

    async def refresh(self, event):
        groups = await authorize(self.key)
        if groups is None:
            await self.close(code=4403)
        elif event.get("scope") in groups:
            await self.send_json({"type": "refresh"})

    async def disconnect(self, code):
        for group in self.groups_joined:
            await self.channel_layer.group_discard(group, self.channel_name)
