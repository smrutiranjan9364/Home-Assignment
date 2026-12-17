"""Asset endpoints: CRUD, CSV import/export, history, labels."""

import csv
import io
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from tracking.api.permissions import audit, scoped_assets, scoped_movements, zone_ids
from tracking.api.serializers import (
    AssetSerializer,
    MovementSerializer,
)
from tracking.api.views.base import AuditedViewSet
from tracking.models import (
    Asset,
    Movement,
    Zone,
)
from tracking.services.notifications import notify
from tracking.services.runtime_settings import unseen_seconds


class AssetViewSet(AuditedViewSet):
    serializer_class = AssetSerializer
    permission_codes = {
        "list": "asset.view",
        "retrieve": "asset.view",
        "create": "asset.create",
        "update": "asset.edit",
        "partial_update": "asset.edit",
        "destroy": "asset.deactivate",
        "deactivate": "asset.deactivate",
        "movements": "asset.view",
        "move": "asset.move",
        "acknowledge": "alert.acknowledge",
        "label": "asset.view",
        "bulk_import": "asset.import",
    }

    def get_queryset(self):
        qs = scoped_assets(
            self.request.user,
            Asset.objects.select_related("current_zone").order_by("name", "id"),
        )
        params = self.request.query_params
        if params.get("search"):
            q = params["search"]
            qs = qs.filter(
                Q(name__icontains=q) | Q(tag_id__icontains=q) | Q(assigned_to__icontains=q)
            )
        for key, field in [("zone", "current_zone_id"), ("category", "category")]:
            if params.get(key):
                if key == "zone" and not params[key].isdigit():
                    raise ValidationError("Invalid zone")
                qs = qs.filter(**{field: params[key]})
        ordering = params.get("ordering", "")
        sort_fields = {
            "name": "name",
            "category": "category",
            "zone": "current_zone__name",
            "assigned_to": "assigned_to",
            "last_seen": "last_seen",
            "tag": "tag_id",
        }
        if ordering.lstrip("-") in sort_fields:
            field = sort_fields[ordering.lstrip("-")]
            qs = qs.order_by(f"-{field}" if ordering.startswith("-") else field, "id")
        if params.get("active", "true") != "all":
            qs = qs.filter(active=params.get("active", "true") == "true")
        if params.get("unseen") == "true":
            cutoff = timezone.now() - timedelta(seconds=unseen_seconds())
            qs = qs.filter(
                Q(last_seen__lt=cutoff) | Q(last_seen__isnull=True, created_at__lt=cutoff),
                active=True,
            )
        if self.action in (
            "update",
            "partial_update",
            "destroy",
            "deactivate",
            "move",
            "acknowledge",
        ):
            qs = qs.select_for_update(of=("self",))
        return qs

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def deactivate(self, request, pk=None):
        obj = self.get_object()
        before = AssetSerializer(obj).data
        with transaction.atomic():
            obj.active = False
            obj.save(update_fields=["active"])
            audit(
                request,
                "asset.deactivate",
                obj.pk,
                before=before,
                after=AssetSerializer(obj).data,
            )
            notify([obj.current_zone_id])
        return Response(AssetSerializer(obj).data)

    @action(detail=True, methods=["get"])
    def movements(self, request, pk=None):
        asset = self.get_object()
        qs = scoped_movements(
            request.user,
            asset.movements.select_related("asset", "from_zone", "to_zone", "actor"),
        )
        return self.get_paginated_response(
            MovementSerializer(self.paginate_queryset(qs), many=True).data
        )

    @action(detail=True, methods=["get"])
    def label(self, request, pk=None):
        from tracking.services.labels import label_pdf

        asset = self.get_object()
        response = HttpResponse(label_pdf(asset), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="label-{asset.pk}.pdf"'
        return response

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def move(self, request, pk=None):
        visible = self.get_object()
        if "zone" not in request.data:
            raise ValidationError({"zone": "Provide a zone ID or null for check-out."})
        target = request.data.get("zone")
        zone = None
        if target is not None:
            if type(target) is not int:
                raise ValidationError({"zone": "Use a zone ID or null for check-out."})
            zone = Zone.objects.filter(pk=target).first()
            if not zone:
                raise ValidationError("Unknown zone.")
        ids = zone_ids(request.user)
        if ids is not None and zone and zone.id not in ids:
            raise PermissionDenied("Destination is outside your scope.")
        with transaction.atomic():
            obj = scoped_assets(request.user, Asset.objects.select_for_update()).get(pk=visible.pk)
            if not obj.active:
                raise ValidationError("Asset is inactive.")
            before = AssetSerializer(obj).data
            old = obj.current_zone_id
            if old == target:
                raise ValidationError("Asset is already at this location.")
            Movement.objects.create(
                asset=obj,
                from_zone_id=old,
                to_zone=zone,
                actor=request.user,
                source="manual",
            )
            obj.custody_zone_id = None if zone else old
            obj.current_zone = zone
            obj.last_seen = timezone.now()
            obj.alert_acknowledged_at = None
            obj.save()
            audit(
                request,
                "asset.move",
                obj.pk,
                before=before,
                after=AssetSerializer(obj).data,
            )
            notify([old, target])
        return Response(AssetSerializer(obj).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def acknowledge(self, request, pk=None):
        obj = self.get_object()
        if not obj.unseen:
            raise ValidationError("Asset does not have an unseen alert.")
        if obj.alert_acknowledged_at:
            raise ValidationError("Alert is already acknowledged.")
        with transaction.atomic():
            before = AssetSerializer(obj).data
            obj.alert_acknowledged_at = timezone.now()
            obj.save(update_fields=["alert_acknowledged_at"])
            audit(
                request,
                "alert.acknowledge",
                obj.pk,
                before=before,
                after=AssetSerializer(obj).data,
            )
            notify([obj.current_zone_id])
        return Response(AssetSerializer(obj).data)

    @action(detail=False, methods=["post"], url_path="import")
    def bulk_import(self, request):
        file = request.FILES.get("file")
        if not file or file.size > 2 * 1024 * 1024:
            raise ValidationError("Upload a CSV file up to 2 MB.")
        try:
            reader = csv.DictReader(io.StringIO(file.read().decode("utf-8-sig")))
            if not {"name", "tag_id", "category"} <= set(reader.fieldnames or []):
                raise ValidationError(
                    "Required columns: name, tag_id, category. Optional: assigned_to, current_zone."
                )
            rows = list(reader)
        except (UnicodeDecodeError, csv.Error):
            raise ValidationError("Invalid UTF-8 CSV.")
        if not 1 <= len(rows) <= 1000:
            raise ValidationError("Import 1–1000 rows at a time.")
        with transaction.atomic():
            for i, row in enumerate(rows, 2):
                values = {
                    k: v
                    for k, v in row.items()
                    if k in ("name", "tag_id", "category", "assigned_to", "current_zone")
                }
                if not values.get("current_zone"):
                    values["current_zone"] = None
                serializer = self.get_serializer(data=values)
                if not serializer.is_valid():
                    raise ValidationError({"row": i, "errors": serializer.errors})
                self.perform_create(serializer)
            audit(request, "asset.import", after={"count": len(rows)})
        return Response({"created": len(rows)}, status=201)
