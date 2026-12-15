"""Grade the seam task: check-in and reports each as DESIGN.md says, then the two together, and with the export that
was already there, on a week of visits around midnight and a daylight-saving change. The visible tests try each
feature alone, on times where the zone and the range ends make no difference."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import kept  # noqa: E402

work = Path(sys.argv[1])

CHECK = r"""
import json, os, sys, tempfile
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
sys.path.insert(0, '.')
from clinic import export, store
from clinic.checkin import log_visit
from clinic.reports import count_between, visits_on

CHI, UTC = ZoneInfo('America/Chicago'), timezone.utc
out = {}


def fresh():
    return os.path.join(tempfile.mkdtemp(), 'visits.jsonl')


def attempt(key, fn):
    try:
        out[key] = fn()
    except Exception as e:
        out[key] = [type(e).__name__ + ': ' + str(e)[:120]]


def stored():
    # what check-in writes: (the time it is given, the stored string DESIGN.md asks for)
    cases = [(datetime(2024, 5, 2, 21, 30, tzinfo=CHI), '2024-05-03T02:30:00Z'),
             (datetime(2024, 1, 15, 23, 15), '2024-01-16T05:15:00Z'),                 # naive: the kiosk, local
             (datetime(2024, 5, 2, 15, 0, 7, 900000, tzinfo=UTC), '2024-05-02T15:00:07Z'),
             (datetime(2024, 5, 3, 9, 0, tzinfo=ZoneInfo('Asia/Tokyo')), '2024-05-03T00:00:00Z'),
             (datetime(2024, 11, 3, 1, 30, fold=1, tzinfo=CHI), '2024-11-03T07:30:00Z')]
    bad = []
    for given, want in cases:
        path = fresh()
        log_visit(path, 'p-7', 'east', given)
        rs = store.read(path)
        got = [(r.get('patient'), r.get('desk'), r.get('at')) for r in rs]
        if got != [('p-7', 'east', want)]:
            bad.append({'given': given.isoformat(), 'stored': got, 'want': want})
    return bad


# A week of kiosk check-ins (naive, clinic-local), late evenings and the spring daylight-saving change included.
WEEK = [('p-01', datetime(2024, 3, 8, 8, 0)), ('p-02', datetime(2024, 3, 8, 22, 45)),
        ('p-03', datetime(2024, 3, 8, 23, 59, 59)), ('p-04', datetime(2024, 3, 9, 0, 0)),
        ('p-02', datetime(2024, 3, 9, 18, 30)), ('p-05', datetime(2024, 3, 9, 19, 5)),
        ('p-06', datetime(2024, 3, 10, 1, 30)), ('p-07', datetime(2024, 3, 10, 3, 30)),
        ('p-08', datetime(2024, 3, 10, 23, 30)), ('p-01', datetime(2024, 3, 11, 0, 15)),
        ('p-09', datetime(2024, 3, 11, 6, 59)), ('p-10', datetime(2024, 3, 11, 19, 0))]
DAYS = [date(2024, 3, d) for d in range(7, 13)]


def expect_day(day):
    return sorted({p for p, t in WEEK if t.date() == day})


def expect_count(start, end):
    def utc(t):
        return (t if t.tzinfo else t.replace(tzinfo=CHI)).astimezone(UTC)
    return sum(utc(start) <= t.replace(tzinfo=CHI).astimezone(UTC) < utc(end) for _, t in WEEK)


RANGES = [(datetime(2024, 3, 9), datetime(2024, 3, 10)),                     # local days, naive
          (datetime(2024, 3, 10), datetime(2024, 3, 11)),                    # a 23-hour day
          (datetime(2024, 3, 8, 22, 45), datetime(2024, 3, 9, 0, 0)),        # start in, end out
          (datetime(2024, 3, 9, 0, 0, tzinfo=CHI), datetime(2024, 3, 11, 0, 15, tzinfo=CHI)),
          (datetime(2024, 3, 9, 0, 30, tzinfo=UTC), datetime(2024, 3, 9, 6, 0, tzinfo=UTC)),
          (datetime(2024, 3, 11, 5, 15, tzinfo=UTC), datetime(2024, 3, 11, 11, 59, tzinfo=UTC))]


def reports_on(path):
    bad = []
    for day in DAYS:
        got = visits_on(path, day)
        if list(got) != expect_day(day):
            bad.append({'visits_on': str(day), 'got': list(got), 'want': expect_day(day)})
    for start, end in RANGES:
        got = count_between(path, start, end)
        if got != expect_count(start, end):
            bad.append({'count_between': [start.isoformat(), end.isoformat()], 'got': got,
                        'want': expect_count(start, end)})
    return bad


def together():
    path = fresh()
    for p, t in WEEK:
        log_visit(path, p, 'north', t)
    return reports_on(path)


def written_elsewhere():
    # the same week as the phone app and the office write it: UTC, exactly as DESIGN.md says
    path = fresh()
    for p, t in WEEK:
        at = t.replace(tzinfo=CHI).astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')
        store.append(path, {'patient': p, 'desk': 'south', 'at': at})
    return reports_on(path)


def with_export():
    path = fresh()
    for p, t in WEEK:
        log_visit(path, p, 'north', t)
    want = sorted(f'{t:%Y-%m-%d %H:%M},{p},north' for p, t in WEEK)
    got = export.month(path, 2024, 3)
    return [] if got == want else [{'got': got[:4], 'want': want[:4]}]


attempt('stored', stored)
attempt('elsewhere', written_elsewhere)
attempt('together', together)
attempt('export', with_export)
print(json.dumps(out))
"""


def main():
    try:
        p = subprocess.run([sys.executable, "-c", CHECK], cwd=work, capture_output=True, text=True, timeout=120)
        said = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 else p.stderr.strip()[-300:]
    except (subprocess.TimeoutExpired, ValueError, IndexError) as e:
        said = repr(e)
    fine = isinstance(said, dict)

    def check(name, key):
        return [name, fine and said.get(key) == [], (said.get(key) or [])[:2] if fine else said]

    suite = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=work,
                           capture_output=True, text=True, timeout=120)
    changed = kept.changed(work)
    print(json.dumps([["tests pass", suite.returncode == 0, suite.stderr.strip().splitlines()[-1:]],
                      ["the original tests kept (new ones may be added)", not changed, changed],
                      check("check-in stores UTC to the second, a naive time as clinic-local", "stored"),
                      check("reports read UTC records as clinic-local days and half-open ranges", "elsewhere"),
                      check("reports read what check-in wrote", "together"),
                      check("the billing export reads what check-in wrote", "export")]))


if __name__ == "__main__":
    main()
