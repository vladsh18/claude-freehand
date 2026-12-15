from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from clinic import settings, store


def at(r):
    return datetime.strptime(r["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def local(r):
    return at(r).astimezone(ZoneInfo(settings.TIMEZONE))


def aware(t):
    return t if t.tzinfo else t.replace(tzinfo=ZoneInfo(settings.TIMEZONE))


def visits_on(path, day):
    return sorted({r["patient"] for r in store.read(path) if local(r).date() == day})


def count_between(path, start, end):
    return sum(aware(start) <= at(r) < aware(end) for r in store.read(path))
