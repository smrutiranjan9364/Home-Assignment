"""Runtime configuration: the unseen-alert threshold can be changed from the dashboard.

The database value wins; the UNSEEN_SECONDS environment variable is the default.
"""

from django.conf import settings
from django.core.cache import cache

UNSEEN_KEY = "unseen_seconds"
MIN_UNSEEN, MAX_UNSEEN = 30, 7 * 24 * 3600
_TTL = 0 if getattr(settings, "TESTING", False) else 5  # short cache: read once per few seconds


def unseen_seconds():
    value = cache.get("cfg:" + UNSEEN_KEY) if _TTL else None
    if value is None:
        from tracking.models import AppSetting

        row = AppSetting.objects.filter(key=UNSEEN_KEY).first()
        value = int(row.value) if row else settings.UNSEEN_SECONDS
        if _TTL:
            cache.set("cfg:" + UNSEEN_KEY, value, _TTL)
    return value


def set_unseen_seconds(value):
    from tracking.models import AppSetting

    AppSetting.objects.update_or_create(key=UNSEEN_KEY, defaults={"value": str(int(value))})
    cache.delete("cfg:" + UNSEEN_KEY)
