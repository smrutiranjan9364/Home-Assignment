"""Zone and reader endpoints."""

from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncHour
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.response import Response

from tracking.api.permissions import scoped_movements, zone_ids
from tracking.api.serializers import (
    AssetSerializer,
    ReaderSerializer,
    ZoneSerializer,
)
from tracking.api.views.base import AuditedViewSet
from tracking.models import (
    Asset,
    Movement,
    Reader,
    Zone,
)


class ZoneViewSet(AuditedViewSet):
    pagination_class = None
    serializer_class = ZoneSerializer
    permission_codes = {
        "list": "dashboard.view",
        "retrieve": "dashboard.view",
        "summary": "dashboard.view",
        "hourly": "dashboard.view",
        "recent": "dashboard.view",
        "create": "infrastructure.manage",
        "update": "infrastructure.manage",
        "partial_update": "infrastructure.manage",
        "destroy": "infrastructure.manage",
    }

    def get_queryset(self):
        ids = zone_ids(self.request.user)
        qs = Zone.objects.order_by("id")
        return qs if ids is None else qs.filter(pk__in=ids)

    @action(detail=False)
    def hourly(self, request):
        """Movements into each visible zone per hour for the last 24 hours (scoped)."""
        now = timezone.now().replace(minute=0, second=0, microsecond=0)
        start = now - timedelta(hours=23)
        zones = list(self.get_queryset())
        rows = (
            scoped_movements(request.user, Movement.objects.filter(timestamp__gte=start))
            .filter(to_zone__in=zones)
            .annotate(hour=TruncHour("timestamp"))
            .values("hour", "to_zone")
            .annotate(n=Count("id"))
        )
        counts = {(r["hour"], r["to_zone"]): r["n"] for r in rows}
        hours = [start + timedelta(hours=i) for i in range(24)]
        return Response(
            {
                "hours": [h.isoformat() for h in hours],
                "series": [
                    {
                        "zone": z.id,
                        "name": z.name,
                        "data": [counts.get((h, z.id), 0) for h in hours],
                    }
                    for z in zones
                ],
            }
        )

    @action(detail=False)
    def recent(self, request):
        """Latest movements between zones (scoped), newest first, for the live floor feed."""
        rows = scoped_movements(request.user, Movement.objects.all()).select_related(
            "asset", "from_zone", "to_zone", "actor"
        )[:20]
        return Response(
            [
                {
                    "id": m.id,
                    "asset": m.asset_id,
                    "asset_name": m.asset.name,
                    "tag_id": m.asset.tag_id,
                    "from_zone": m.from_zone.name if m.from_zone else None,
                    "to_zone": m.to_zone.name if m.to_zone else None,
                    "timestamp": m.timestamp,
                    "source": m.source,
                    "actor": m.actor.username if m.actor else None,
                }
                for m in rows
            ]
        )

    @action(detail=False)
    def summary(self, request):
        result = []
        for zone in self.get_queryset():
            assets = Asset.objects.filter(current_zone=zone, active=True).order_by("name")
            result.append(
                {
                    **ZoneSerializer(zone).data,
                    "count": assets.count(),
                    "assets": AssetSerializer(assets, many=True).data,
                }
            )
        return Response(result)


class ReaderViewSet(AuditedViewSet):
    pagination_class = None
    serializer_class = ReaderSerializer
    permission_codes = {
        "list": "dashboard.view",
        "retrieve": "dashboard.view",
        "create": "infrastructure.manage",
        "update": "infrastructure.manage",
        "partial_update": "infrastructure.manage",
        "destroy": "infrastructure.manage",
    }

    def get_queryset(self):
        qs = Reader.objects.select_related("zone").order_by("reader_id")
        ids = zone_ids(self.request.user)
        return qs if ids is None else qs.filter(zone_id__in=ids)
