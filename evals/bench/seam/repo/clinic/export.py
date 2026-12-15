"""The monthly export for the billing office: one row per visit in a calendar month, in the clinic's zone."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from clinic import settings, store


def when(record):
    return datetime.strptime(record["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def month(path, year, number):
    zone = ZoneInfo(settings.TIMEZONE)
    rows = []
    for r in store.read(path):
        local = when(r).astimezone(zone)
        if (local.year, local.month) == (year, number):
            rows.append(f"{local:%Y-%m-%d %H:%M},{r['patient']},{r['desk']}")
    return sorted(rows)
