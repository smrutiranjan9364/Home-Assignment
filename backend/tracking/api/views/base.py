"""Shared base viewset that audits every write."""

from django.db import transaction
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from tracking.api.permissions import audit
from tracking.services.notifications import notify


class AuditedViewSet(viewsets.ModelViewSet):
    @transaction.atomic
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        with transaction.atomic():
            obj = serializer.save()
            audit(
                self.request,
                f"{obj._meta.model_name}.create",
                obj.pk,
                after=dict(serializer.data),
            )
            notify([getattr(obj, "current_zone_id", None), getattr(obj, "zone_id", None)])

    def perform_update(self, serializer):
        before = dict(self.get_serializer(serializer.instance).data)
        with transaction.atomic():
            obj = serializer.save()
            audit(
                self.request,
                f"{obj._meta.model_name}.update",
                obj.pk,
                before=before,
                after=dict(serializer.data),
            )
            notify([getattr(obj, "current_zone_id", None), getattr(obj, "zone_id", None)])

    def perform_destroy(self, instance):
        before = dict(self.get_serializer(instance).data)
        with transaction.atomic():
            audit(
                self.request,
                f"{instance._meta.model_name}.delete",
                instance.pk,
                before=before,
            )
            from django.db.models.deletion import ProtectedError

            try:
                instance.delete()
            except ProtectedError:
                raise ValidationError("This record is in use and cannot be deleted.")
            notify(
                [
                    getattr(instance, "current_zone_id", None),
                    getattr(instance, "custody_zone_id", None),
                    getattr(instance, "zone_id", None),
                ]
            )
