"""Audit log, scheduled report and rejected-scan endpoints."""

from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from tracking.api.permissions import audit, scoped_movements
from tracking.api.serializers import (
    AuditSerializer,
    ReportSerializer,
)
from tracking.models import (
    AuditLog,
    Movement,
    RejectedScan,
    Report,
)


class AuditViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditSerializer
    permission_codes = {"list": "audit.view", "retrieve": "audit.view"}

    def get_queryset(self):
        qs = AuditLog.objects.select_related("actor").all()
        for key in ("action", "target"):
            if self.request.query_params.get(key):
                qs = qs.filter(**{f"{key}__icontains": self.request.query_params[key]})
        if self.request.query_params.get("actor"):
            qs = qs.filter(actor__username__icontains=self.request.query_params["actor"])
        return qs


class ReportViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ReportSerializer
    queryset = Report.objects.order_by("-day")
    permission_codes = {
        "list": "report.download",
        "retrieve": "report.download",
        "download": "report.download",
    }

    @action(detail=False)
    def download(self, request):
        from tracking.tasks import movement_csv

        raw = request.query_params.get("day", timezone.localdate().isoformat())
        try:
            day = parse_date(raw)
        except (ValueError, TypeError):
            day = None
        if not day:
            raise ValidationError("Use a date in YYYY-MM-DD format.")
        # Always apply current scope. Never expose a global worker-generated file.
        qs = scoped_movements(request.user, Movement.objects.filter(timestamp__date=day))
        content = movement_csv(qs)
        audit(request, "report.download", day)
        response = HttpResponse(content, content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="trackpoint-{day}.csv"'
        return response


class RejectedScanViewSet(viewsets.ReadOnlyModelViewSet):
    """Messages the pipeline refused (bad RSSI, unknown tag, malformed JSON...). Plant-wide, so admin only."""

    pagination_class = None
    permission_codes = {"list": "infrastructure.manage"}

    def list(self, request, *args, **kwargs):
        rows = RejectedScan.objects.all()[:50]
        return Response(
            [
                {
                    "id": r.id,
                    "topic": r.topic,
                    "reader_id": r.reader_id,
                    "tag_id": r.tag_id,
                    "reason": r.reason,
                    "payload": r.payload,
                    "received_at": r.received_at,
                }
                for r in rows
            ]
        )
