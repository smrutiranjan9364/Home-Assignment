"""Demo-only reader simulator endpoint (publishes real MQTT messages)."""

import json
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from tracking.api.permissions import audit
from tracking.models import (
    Asset,
    Reader,
)
from tracking.services.mqtt_messages import mqtt_auth

SIM_FAULTS = {
    "bad_rssi": "RSSI outside -150..0",
    "unknown_tag": "Tag that is not registered",
    "unknown_reader": "Reader that is not registered",
    "topic_mismatch": "Payload reader differs from MQTT topic",
    "future_ts": "Timestamp one hour in the future",
    "old_ts": "Timestamp two days old",
    "no_timezone": "Timestamp without a timezone",
    "malformed_json": "Payload is not valid JSON",
}


class BrokerUnavailable(APIException):
    status_code = 503
    default_detail = "The MQTT broker is not reachable."


class SimulatorView(APIView):
    """Publish one test scan to the real MQTT broker, so the whole pipeline is exercised.

    Valid scans are checked against known readers/tags first; with a `fault` the message is deliberately
    broken and sent as-is, so the dashboard's rejected-scan list can show how it is refused.
    """

    permission_codes = {"get": "infrastructure.manage", "post": "infrastructure.manage"}

    def get(self, request):
        self.require_enabled()
        return Response({"faults": SIM_FAULTS})

    @staticmethod
    def require_enabled():
        if not settings.SIMULATOR_CONTROLS:
            raise NotFound("Simulator controls are disabled.")

    def post(self, request):
        self.require_enabled()
        reader_id = str(request.data.get("reader_id") or "")
        tag_id = str(request.data.get("tag_id") or "")
        fault = request.data.get("fault") or None
        try:
            rssi = float(request.data.get("rssi", -50))
        except (TypeError, ValueError):
            raise ValidationError({"rssi": "Enter a number."})
        if fault is not None and fault not in SIM_FAULTS:
            raise ValidationError({"fault": "Unknown fault type."})
        if fault is None:
            if not Reader.objects.filter(reader_id=reader_id).exists():
                raise ValidationError({"reader_id": "Choose a registered reader."})
            if not Asset.objects.filter(tag_id=tag_id, active=True).exists():
                raise ValidationError({"tag_id": "Choose a registered, active tag."})
            if not -150 <= rssi <= 0:
                raise ValidationError({"rssi": "Use a value between -150 and 0."})
        topic_reader = reader_id or "RDR-STORES"
        ts = timezone.now()
        body = {
            "reader_id": topic_reader,
            "tag_id": tag_id or "TAG-0001",
            "rssi": rssi,
            "ts": ts.isoformat(),
        }
        if fault == "bad_rssi":
            body["rssi"] = 999
        elif fault == "unknown_tag":
            body["tag_id"] = "TAG-UNKNOWN"
        elif fault == "unknown_reader":
            topic_reader = body["reader_id"] = "RDR-GHOST"
        elif fault == "topic_mismatch":
            body["reader_id"] = "RDR-OTHER"
        elif fault == "future_ts":
            body["ts"] = (ts + timedelta(hours=1)).isoformat()
        elif fault == "old_ts":
            body["ts"] = (ts - timedelta(days=2)).isoformat()
        elif fault == "no_timezone":
            body["ts"] = ts.replace(tzinfo=None).isoformat()
        payload = "{not json" if fault == "malformed_json" else json.dumps(body)
        topic = f"factory/{topic_reader}/scans"
        try:
            from paho.mqtt import publish

            publish.single(
                topic,
                payload,
                qos=1,
                hostname=settings.MQTT_HOST,
                port=settings.MQTT_PORT,
                client_id="trackpoint-dashboard-simulator",
                auth=mqtt_auth(),
            )
        except OSError:
            raise BrokerUnavailable()
        audit(request, "simulator.scan", topic, after={"fault": fault, "tag_id": body["tag_id"]})
        return Response({"topic": topic, "payload": payload, "fault": fault}, status=202)
