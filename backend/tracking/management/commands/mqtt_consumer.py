import logging
import signal
import time

from django.conf import settings
from django.core.management.base import BaseCommand

from tracking.services.mqtt_messages import build_client

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Consume MQTT scans and reader heartbeats."

    def handle(self, *args, **options):
        client = build_client(
            on_subscribed=lambda: self.stdout.write("MQTT connected and subscribed"),
        )
        stopped = False

        def stop(*_):
            nonlocal stopped
            stopped = True
            client.disconnect()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        while not stopped:
            try:
                client.connect(settings.MQTT_HOST, settings.MQTT_PORT, 60)
                client.loop_forever(retry_first_connection=True)
            except OSError:
                logger.warning("Broker unavailable; retrying in 3 seconds")
                time.sleep(3)
