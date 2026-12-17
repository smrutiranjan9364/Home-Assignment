import csv
import io
from datetime import timedelta
from pathlib import Path

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from tracking.models import Movement, Report


def safe_cell(value):
    text = str(value or "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else text


def movement_csv(qs):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["Time (UTC)", "Asset", "Tag ID", "From zone", "To zone", "Source", "Moved by"])
    for m in (
        qs.select_related("asset", "from_zone", "to_zone", "actor")
        .order_by("timestamp", "id")
        .iterator()
    ):
        writer.writerow(
            [
                safe_cell(x)
                for x in [
                    m.timestamp.isoformat(),
                    m.asset.name,
                    m.asset.tag_id,
                    m.from_zone.name if m.from_zone else "Unassigned",
                    m.to_zone.name if m.to_zone else "Checked out",
                    m.source,
                    m.actor.username if m.actor else "RFID reader",
                ]
            ]
        )
    return stream.getvalue()


@shared_task
def daily_report(day=None):
    date = (
        timezone.datetime.strptime(day, "%Y-%m-%d").date()
        if day
        else timezone.localdate() - timedelta(days=1)
    )
    content = movement_csv(Movement.objects.filter(timestamp__date=date))
    root = Path(settings.REPORT_ROOT)
    root.mkdir(parents=True, exist_ok=True)
    name = f"movements-{date}.csv"
    tmp = root / (name + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(root / name)
    Report.objects.update_or_create(day=date, defaults={"filename": name})
    return name
