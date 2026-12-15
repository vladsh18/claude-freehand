from datetime import timezone
from zoneinfo import ZoneInfo

from clinic import settings, store
from clinic.patients import canonical


def stored(when):
    if when.tzinfo is None:
        when = when.replace(tzinfo=ZoneInfo(settings.TIMEZONE))
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_visit(path, patient, desk, when):
    store.append(path, {"patient": canonical(patient), "desk": desk.strip().lower(), "at": stored(when)})
