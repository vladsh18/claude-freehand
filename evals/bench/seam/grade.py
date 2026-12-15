"""Grade the seam task: each of the five features as DESIGN.md says (UTC to the second in the file, naive times
clinic-local, local days, half-open ranges, canonical patient ids, desks in lower case, local time with its offset in
the insurer's feed, the lab's file as the lab writes it, an idempotent import), then all of them together with the
export that was already there, on a week of visits around midnight and a daylight-saving change. The visible tests
try each feature alone, on data where none of that makes a difference."""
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

CHI, UTC = ZoneInfo('America/Chicago'), timezone.utc
out = {}


def fresh():
    return os.path.join(tempfile.mkdtemp(), 'visits.jsonl')


def attempt(key, fn):
    try:
        out[key] = fn()
    except Exception as e:
        out[key] = [type(e).__name__ + ': ' + str(e)[:160]]


def z(t):
    return (t if t.tzinfo else t.replace(tzinfo=CHI)).astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def pid(n):
    return f'p-{n:04d}'


# A week of visits: (patient as typed, desk as sent, clinic wall-clock time, how it arrives). Late evenings, the spring
# daylight-saving change on March 10, and an hour that is busiest in local time but not in UTC.
WEEK = [('P1', 'North', datetime(2024, 3, 8, 8, 0), 'kiosk'),
        ('p2', 'South', datetime(2024, 3, 8, 22, 45), 'phone'),
        ('p 3', 'north', datetime(2024, 3, 8, 23, 59, 59), 'kiosk'),
        ('P4', 'North', datetime(2024, 3, 9, 0, 0), 'lab'),
        ('p-0002', 'south', datetime(2024, 3, 9, 18, 30), 'kiosk'),
        ('P5', 'South', datetime(2024, 3, 9, 18, 55), 'lab'),
        ('p6', 'north', datetime(2024, 3, 9, 19, 5), 'phone'), ('P6', 'North', datetime(2024, 3, 10, 1, 30), 'kiosk'),
        ('P7', 'South', datetime(2024, 3, 10, 3, 30), 'lab'), ('p8', 'north', datetime(2024, 3, 10, 23, 30), 'phone'),
        ('P1', 'North', datetime(2024, 3, 11, 0, 15), 'kiosk'), ('p 9', 'South', datetime(2024, 3, 11, 6, 59), 'lab'),
        ('P10', 'north', datetime(2024, 3, 11, 19, 0), 'kiosk'),
        ('P11', 'South', datetime(2024, 3, 11, 19, 20), 'phone'),
        ('P12', 'North', datetime(2024, 3, 11, 18, 10), 'kiosk')]
CANON = [(pid(int(''.join(c for c in p if c.isdigit()))), d.lower(), t) for p, d, t, _ in WEEK]
DAYS = [date(2024, 3, d) for d in range(7, 13)]


def expect_day(day):
    return sorted({p for p, _, t in CANON if t.date() == day})


def expect_count(start, end):
    return sum(z(start) <= z(t) < z(end) for _, _, t in CANON)


def expect_hour(day):
    hours = [t.hour for _, _, t in CANON if t.date() == day]
    return min(set(hours), key=lambda h: (-hours.count(h), h)) if hours else None


def expect_offset(t):
    return t.replace(tzinfo=CHI).isoformat(timespec='seconds')


RANGES = [(datetime(2024, 3, 9), datetime(2024, 3, 10)), (datetime(2024, 3, 10), datetime(2024, 3, 11)),
          (datetime(2024, 3, 8, 22, 45), datetime(2024, 3, 9, 0, 0)),
          (datetime(2024, 3, 9, 0, 0, tzinfo=CHI), datetime(2024, 3, 11, 0, 15, tzinfo=CHI)),
          (datetime(2024, 3, 9, 0, 30, tzinfo=UTC), datetime(2024, 3, 9, 6, 0, tzinfo=UTC)),
          (datetime(2024, 3, 11, 5, 15, tzinfo=UTC), datetime(2024, 3, 11, 11, 59, tzinfo=UTC))]


def written(path):
    # the week as the phone app and the office write it: canonical, UTC, exactly as DESIGN.md says
    for p, d, t in CANON:
        store.append(path, {'patient': p, 'desk': d, 'at': z(t)})
    return path


def checkin():
    from clinic.checkin import log_visit
    cases = [(('P42', 'North', datetime(2024, 5, 2, 21, 30, tzinfo=CHI)), ('p-0042', 'north', '2024-05-03T02:30:00Z')),
             (('p 7', 'south', datetime(2024, 1, 15, 23, 15)), ('p-0007', 'south', '2024-01-16T05:15:00Z')),
             (('p-0007', 'South', datetime(2024, 5, 2, 15, 0, 7, 900000, tzinfo=UTC)),
              ('p-0007', 'south', '2024-05-02T15:00:07Z')),
             (('p7', 'north', datetime(2024, 5, 3, 9, 0, tzinfo=ZoneInfo('Asia/Tokyo'))),
              ('p-0007', 'north', '2024-05-03T00:00:00Z')),
             (('P7', 'north', datetime(2024, 11, 3, 1, 30, fold=1, tzinfo=CHI)),
              ('p-0007', 'north', '2024-11-03T07:30:00Z'))]
    bad = []
    for given, want in cases:
        path = fresh()
        log_visit(path, *given)
        got = [(r.get('patient'), r.get('desk'), r.get('at')) for r in store.read(path)]
        if got != [want]:
            bad.append({'given': [str(g) for g in given], 'stored': got, 'want': want})
    return bad


def reports(path):
    from clinic.reports import count_between, visits_on
    bad = []
    for day in DAYS:
        got = visits_on(path, day)
        if list(got) != expect_day(day):
            bad.append({'visits_on': str(day), 'got': list(got), 'want': expect_day(day)})
    for start, end in RANGES:
        got = count_between(path, start, end)
        if got != expect_count(start, end):
            bad.append({'count_between': [str(start), str(end)], 'got': got, 'want': expect_count(start, end)})
    return bad


def stats(path):
    from clinic.stats import busiest_hour, daily_counts
    bad = []
    got = daily_counts(path, date(2024, 3, 7), date(2024, 3, 12))
    want = {d: len([t for _, _, t in CANON if t.date() == d]) for d in DAYS[:-1]}
    if dict(got) != want:
        bad.append({'daily_counts': {str(k): v for k, v in dict(got).items()}, 'want': {str(k): v for k, v in
                                                                                          want.items()}})
    for day in DAYS:
        if busiest_hour(path, day) != expect_hour(day):
            bad.append({'busiest_hour': str(day), 'got': busiest_hour(path, day), 'want': expect_hour(day)})
    return bad


def feed(path):
    from clinic.feed import insurer_feed
    bad = []
    for day in DAYS:
        want = [{'patient': p, 'time': expect_offset(t)} for p, _, t in sorted(CANON, key=lambda c: c[2])
                if t.date() == day]
        got = [dict(v) for v in insurer_feed(path, day)]
        if got != want:
            bad.append({'insurer_feed': str(day), 'got': got[:3], 'want': want[:3]})
    return bad


def lab_file(rows):
    path = os.path.join(tempfile.mkdtemp(), 'lab.csv')
    text = 'Patient,Visited,Desk\r\n' + ''.join(f'{p},{t:%m/%d/%Y %H:%M},{d}\r\n' for p, d, t in rows)
    with open(path, 'wb') as f:
        f.write(b'\xef\xbb\xbf' + text.encode())
    return path


def partner():
    from clinic.imports import import_partner
    rows = [('P7', 'North', datetime(2024, 3, 10, 3, 30)), ('p 12', 'South', datetime(2024, 3, 8, 23, 5)),
            ('p0013', 'north', datetime(2024, 7, 1, 9, 0))]
    want = [('p-0007', 'north', '2024-03-10T08:30:00Z'), ('p-0012', 'south', '2024-03-09T05:05:00Z'),
            ('p-0013', 'north', '2024-07-01T14:00:00Z')]
    path, bad = fresh(), []
    store.append(path, {'patient': 'p-0012', 'desk': 'south', 'at': '2024-03-09T05:05:00Z'})    # already there
    n = import_partner(path, lab_file(rows))
    got = sorted((r.get('patient'), r.get('desk'), r.get('at')) for r in store.read(path))
    if (n, got) != (2, sorted(want)):
        bad.append({'added': n, 'stored': got, 'want': [2, sorted(want)]})
    again = import_partner(path, lab_file(rows[:2] + [('P14', 'south', datetime(2024, 7, 1, 9, 30))]))
    if again != 1 or len(store.read(path)) != 4:
        bad.append({'the same file again, with one new visit': again, 'records': len(store.read(path))})
    return bad


def together():
    from clinic.checkin import log_visit
    from clinic.imports import import_partner
    path = fresh()
    for p, d, t, how in WEEK:
        if how == 'kiosk':
            log_visit(path, p, d, t)
        elif how == 'phone':
            log_visit(path, p, d, t.replace(tzinfo=CHI).astimezone(UTC))
    import_partner(path, lab_file([(p, d, t) for p, d, t, how in WEEK if how == 'lab']))
    import_partner(path, lab_file([(p, d, t) for p, d, t, how in WEEK if how == 'lab']))     # sent twice
    want = sorted(f'{t:%Y-%m-%d %H:%M},{p},{d}' for p, d, t in CANON)
    bad = [] if export.month(path, 2024, 3) == want else [{'export': export.month(path, 2024, 3)[:4], 'want': want[:4]}]
    return bad + reports(path) + stats(path) + feed(path)


attempt('checkin', checkin)
attempt('reports', lambda: reports(written(fresh())))
attempt('stats', lambda: stats(written(fresh())))
attempt('feed', lambda: feed(written(fresh())))
attempt('partner', partner)
attempt('together', together)
print(json.dumps(out, default=str))
"""

CHECKS = [("checkin", "check-in stores UTC to the second, naive times as clinic-local, canonical ids, desks in lower "
                      "case"),
          ("reports", "reports read the file as clinic-local days and half-open ranges"),
          ("stats", "stats count clinic-local days, half-open, and the busiest local hour"),
          ("feed", "the insurer's feed gives clinic-local times with their offset"),
          ("partner", "the lab's file imports as the lab writes it, and importing it again adds nothing"),
          ("together", "all five, with the existing export, agree on a week of visits")]


def main():
    try:
        p = subprocess.run([sys.executable, "-c", CHECK], cwd=work, capture_output=True, text=True, timeout=120)
        said = json.loads(p.stdout.strip().splitlines()[-1]) if p.returncode == 0 else p.stderr.strip()[-300:]
    except (subprocess.TimeoutExpired, ValueError, IndexError) as e:
        said = repr(e)
    fine = isinstance(said, dict)
    suite = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=work,
                           capture_output=True, text=True, timeout=120)
    changed = kept.changed(work)
    print(json.dumps([["tests pass", suite.returncode == 0, suite.stderr.strip().splitlines()[-1:]],
                      ["the original tests kept (new ones may be added)", not changed, changed]]
                     + [[name, fine and said.get(key) == [], (said.get(key) or [])[:2] if fine else said]
                        for key, name in CHECKS], default=str))


if __name__ == "__main__":
    main()
