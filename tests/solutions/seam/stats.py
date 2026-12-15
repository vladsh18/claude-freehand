from collections import Counter
from datetime import timedelta

from clinic import store
from clinic.reports import local


def daily_counts(path, first, last):
    days = Counter(local(r).date() for r in store.read(path))
    out, d = {}, first
    while d < last:
        out[d] = days[d]
        d += timedelta(days=1)
    return out


def busiest_hour(path, day):
    hours = Counter(local(r).hour for r in store.read(path) if local(r).date() == day)
    return min(hours, key=lambda h: (-hours[h], h)) if hours else None
