from clinic import store
from clinic.reports import at, local


def insurer_feed(path, day):
    rs = sorted((r for r in store.read(path) if local(r).date() == day), key=at)
    return [{"patient": r["patient"], "time": local(r).isoformat(timespec="seconds")} for r in rs]
