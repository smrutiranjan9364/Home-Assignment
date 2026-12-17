"""Live-dashboard notifications over the channel layer."""

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

logger = logging.getLogger(__name__)


def notify(zones):
    # Invalidation only, never asset data. Clients fetch fresh permission-scoped state.
    def send():
        try:
            layer = get_channel_layer()
            for group in ["scope_all"] + [f"zone_{z}" for z in set(zones) if z is not None]:
                async_to_sync(layer.group_send)(group, {"type": "refresh", "scope": group})
        except Exception:
            logger.exception("Live notification failed; dashboard will retry via polling")

    transaction.on_commit(send)
