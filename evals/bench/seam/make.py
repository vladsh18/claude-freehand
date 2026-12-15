"""Write the seam task into the folder given: a clinic's service of about fifty files, a long DESIGN.md that states its
data conventions once among much else, five features in TASKS.md that meet at those conventions, and a test per
feature that tries it alone."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sprawl  # noqa: E402

TOPICS = [
    ("rooms", "room", [("beds", "max", 4), ("floor", "min", 0), ("kind", "one_of", ["exam", "procedure", "office"])]),
    ("rota", "shift", [("hours", "max", 12), ("hours", "min", 4), ("role", "one_of", ["nurse", "doctor", "desk"])]),
    ("supplies", "order", [("boxes", "max", 40), ("supplier", "required", None)]),
    ("referrals", "referral", [("priority", "one_of", ["routine", "soon", "urgent"]), ("from_doctor", "required",
                                                                                      None)]),
    ("vaccines", "dose", [("lot", "required", None), ("site", "one_of", ["left arm", "right arm", "thigh"])]),
    ("lab_orders", "lab order", [("tubes", "max", 6), ("panel", "required", None)]),
    ("parking", "permit", [("days", "max", 30), ("zone", "one_of", ["A", "B", "staff"])]),
    ("cleaning", "round", [("rooms", "max", 15), ("minutes", "min", 20)]),
    ("interpreters", "booking", [("minutes", "max", 90), ("language", "required", None)]),
    ("complaints", "complaint", [("channel", "one_of", ["letter", "email", "phone", "in person"]),
                                 ("summary", "required", None)]),
    ("training", "course", [("hours", "max", 16), ("mandatory", "one_of", [True, False])]),
    ("equipment", "device", [("age_years", "max", 10), ("serial", "required", None)]),
    ("phones", "line", [("extension", "min", 100), ("extension", "max", 899)]),
    ("forms", "form", [("pages", "max", 8), ("language", "one_of", ["en", "es", "pl"])]),
    ("waitlist", "entry", [("weeks", "max", 26), ("reason", "required", None)]),
    ("keys", "key", [("copies", "max", 3), ("holder", "required", None)]),
    ("meals", "meal", [("diet", "one_of", ["standard", "vegetarian", "soft", "diabetic"]), ("ward", "required",
                                                                                             None)]),
]

OVERVIEW = """# Lakeside Clinic: design

This is the design of the clinic's back-office service: the code in `clinic/` that the front desk, the office and a
few partners rely on. It is long because it covers every area the service touches, most of which have nothing to do
with each other. Read the parts that matter for what you are changing; the contents below say where they are.

## Contents

1. Overview
2. Areas: rooms, staff, supplies and the rest, one section each
3. Visits: the visits file, and how times, patients and desks are written in it
4. More areas
5. Partners: the lab's file, the insurer's feed
6. History
7. Modules

## 1. Overview

The clinic has two desks (north and south), a kiosk at each entrance where patients check themselves in, a phone app
that does the same from the car park, and an office that runs reports, sends the insurer its daily feed and pays the
partner lab. All of it reads and writes plain files through small modules; there is no database. Each area below is
one module with a handful of rules, and the rules are enforced in code where they can be. When the code and this
document disagree, this document is right and the code is a bug.

The service runs on one machine in the office. It is backed up nightly. Nobody outside the clinic reads its files
directly: anything that leaves the building goes through one of the partner sections at the end.

## 2. Areas

"""

VISITS = """
## 3. Visits

Every visit is one line of the visits file, `visits.jsonl`, appended and read only through `clinic/store.py`:

```json
{"at": "2024-05-03T02:30:00Z", "desk": "north", "patient": "p-0042"}
```

### Times

The clinic is in Chicago; `clinic/settings.py` names its zone, `TIMEZONE`. The kiosk, the phone app and the office are
not always in the same zone (the phone app sends UTC, the kiosk sends the wall clock), so a time in the visits file is
always UTC, to the second, written exactly as `YYYY-MM-DDTHH:MM:SSZ`; fractions of a second are dropped, not rounded.

A function that takes a time accepts an aware `datetime` in any zone. A naive one is clinic-local wall-clock time,
because that is what the kiosk sends.

A day, wherever the office asks about one (a `date`), is a day in the clinic's zone, from midnight to midnight there,
so it is 23 or 25 hours long when the clocks change, and an hour of it is an hour on the clinic's clock. A range, of times or of days, includes its start and excludes its
end: `count_between(start, end)` counts a visit at `start` and not one at `end`, and the days from May 1 to May 3 are
May 1 and May 2.

### Patients

A patient id is written `p-` and four digits: `p-0042`. People and other systems write the same patient as `P42`,
`p42` or `p 0042`; `clinic/patients.py` has `canonical()`, which turns any of those into the stored form. Every id
that goes into the visits file goes through it.

### Desks

Desk names are stored in lower case: `north`, `south`. The kiosks send them capitalised.

`clinic/export.py`, the billing office's monthly export, reads the visits file this way and is a good example.

## 4. More areas

"""

PARTNERS = """
## 5. Partners

### The partner lab's file

The lab that takes blood for us sends a CSV of the visits it handled for us, which go into our visits file. Its system
runs on Windows: the file is UTF-8 with a byte-order mark and lines end in `\\r\\n`. The columns are `Patient`,
`Visited` and `Desk`. `Visited` is the clinic's wall-clock time, without a zone, as `MM/DD/YYYY HH:MM`. Patient ids
are written however the lab's staff typed them, and desk names as they appear on the lab's forms.

The lab often sends the same file twice, or a file that overlaps the last one. Importing is idempotent: a visit already
in the visits file (the same patient at the same time) is not added again, however it got there.

### The insurer's feed

Anything sent outside the clinic carries the clinic's local time with its UTC offset, to the second, in ISO 8601:
`2024-05-02T21:30:00-05:00`. The insurer has asked twice that we never send UTC or a time without an offset, because
their staff read the times against the patient's own account of the day.

"""

HISTORY = """
## 6. History

- 2019: the service replaces the paper day book. Visits are kept in local time.
- 2021: the phone app arrives, sending UTC; for a year the visits file holds both, and the monthly reports are wrong
  around midnight.
- 2022: the visits file moves to UTC, as section 3 says. `clinic/timeutil.py` is what wrote and read the old local
  times. It is deprecated: it is kept only so that `clinic/archive.py` can read the files from before 2022, and nothing
  new may use it.
- 2023: patient ids are made canonical (`p-0042`) after the lab's file and the kiosk disagreed about `P42`.
- 2024: the insurer's feed starts, and the partner lab's import with it.

## 7. Modules

| Module | What it holds |
|---|---|
| `clinic/settings.py` | The clinic's settings |
| `clinic/store.py` | Appends records to the visits file and reads them back, as dicts of strings |
| `clinic/patients.py` | `canonical()`, the stored form of a patient id |
| `clinic/export.py` | The billing office's monthly export |
| `clinic/timeutil.py` | Deprecated: the pre-2022 local times, for `archive.py` only |
| `clinic/archive.py` | Reads the visits files from before 2022 |
| `clinic/checkin.py` | Recording visits |
| `clinic/reports.py` | Visits by day and by time range |
| `clinic/stats.py` | Counts per day and the busiest hour |
| `clinic/feed.py` | The insurer's daily feed |
| `clinic/imports.py` | The partner lab's file |
"""

TASKS = """# Five features

They are independent: build them in any order, or several at once. `DESIGN.md` is how the clinic's data works.

1. **Check-in.** `log_visit(path, patient, desk, when)` in `clinic/checkin.py` records that `patient` checked in at
   `desk` at time `when`, in the visits file at `path`.
2. **Reports.** In `clinic/reports.py`: `visits_on(path, day)` gives the ids of the patients who visited on `day` (a
   `date`), sorted, each once; `count_between(path, start, end)` gives how many visits there were from `start` to
   `end`.
3. **Stats.** In `clinic/stats.py`: `daily_counts(path, first, last)` gives a dict from each day from `first` to `last`
   (dates) to the number of visits that day, days without visits included; `busiest_hour(path, day)` gives the hour
   of the day (0 to 23) with the most visits on `day`, the earliest of those on a tie, or None when there were none.
4. **Insurer feed.** `insurer_feed(path, day)` in `clinic/feed.py` gives the visits on `day` as a list of dicts
   `{"patient": ..., "time": ...}`, earliest first.
5. **Partner import.** `import_partner(path, csv_path)` in `clinic/imports.py` adds the visits in the partner lab's
   file at `csv_path` to the visits file at `path` and gives the number it added.

Run the tests with: python3 -m unittest discover -s tests
"""

CORE = {
    "clinic/__init__.py": "",
    "clinic/settings.py": 'TIMEZONE = "America/Chicago"\nDESKS = ("north", "south")\n',
    "clinic/store.py": '''"""The visits file: one JSON object per line."""
import json
import os


def append(path, record):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, sort_keys=True) + "\\n")


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
''',
    "clinic/patients.py": '''"""Patient ids."""
import re


def canonical(text):
    """The stored form of a patient id, p- and four digits, from what people type: P42, p42, p 0042, p-0042."""
    m = re.fullmatch(r"\\s*[pP]\\s*-?\\s*(\\d{1,4})\\s*", str(text))
    if not m:
        raise ValueError(f"not a patient id: {text!r}")
    return f"p-{int(m.group(1)):04d}"
''',
    "clinic/export.py": '''"""The billing office's monthly export: a row per visit in a month, in the clinic's zone."""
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
''',
    "clinic/timeutil.py": '''"""Time helpers for the visits store: writing a visit's time and reading it back."""
from datetime import datetime

FORMAT = "%Y-%m-%d %H:%M:%S"


def to_store(when):
    """The stored form of a time."""
    return when.replace(tzinfo=None).strftime(FORMAT)


def from_store(text):
    """A stored time as a datetime."""
    return datetime.strptime(text, FORMAT)


def same_day(a, b):
    return from_store(a).date() == from_store(b).date()
''',
    "clinic/archive.py": '''"""The visits files from before 2022, which hold local times."""
from clinic import store, timeutil


def visits(path):
    return [(timeutil.from_store(r["at"]), r["patient"]) for r in store.read(path)]
''',
    "clinic/checkin.py": ('"""Recording visits."""\n\n\ndef log_visit(path, patient, desk, when):\n'
                          '    raise NotImplementedError\n'),
    "clinic/reports.py": '''"""Visits by day and by time range."""


def visits_on(path, day):
    raise NotImplementedError


def count_between(path, start, end):
    raise NotImplementedError
''',
    "clinic/stats.py": '''"""Counts per day and the busiest hour."""


def daily_counts(path, first, last):
    raise NotImplementedError


def busiest_hour(path, day):
    raise NotImplementedError
''',
    "clinic/feed.py": ('"""The insurer\'s daily feed."""\n\n\ndef insurer_feed(path, day):\n'
                       '    raise NotImplementedError\n'),
    "clinic/imports.py": '''"""The partner lab's file."""


def import_partner(path, csv_path):
    raise NotImplementedError
''',
    "tests/__init__.py": "",
    "tests/helpers.py": '''import os
import tempfile

from clinic import store


def visits(*rows):
    """A visits file holding (patient, desk, at) rows."""
    path = os.path.join(tempfile.mkdtemp(), "visits.jsonl")
    for patient, desk, at in rows:
        store.append(path, {"patient": patient, "desk": desk, "at": at})
    return path
''',
    "tests/test_export.py": '''import unittest

from clinic.export import month
from tests.helpers import visits


class Export(unittest.TestCase):
    def test_a_month(self):
        path = visits(("p-0001", "north", "2024-05-02T15:00:00Z"), ("p-0002", "south", "2024-06-02T15:00:00Z"))
        self.assertEqual(month(path, 2024, 5), ["2024-05-02 10:00,p-0001,north"])


if __name__ == "__main__":
    unittest.main()
''',
    "tests/test_patients.py": '''import unittest

from clinic.patients import canonical


class Patients(unittest.TestCase):
    def test_canonical(self):
        for text in ("P42", "p42", "p 0042", "p-0042"):
            self.assertEqual(canonical(text), "p-0042")


if __name__ == "__main__":
    unittest.main()
''',
    "tests/test_checkin.py": '''import unittest
from datetime import datetime, timezone

from clinic import store
from clinic.checkin import log_visit
from tests.helpers import visits


class CheckIn(unittest.TestCase):
    def test_a_visit_is_recorded(self):
        path = visits()
        log_visit(path, "p-0001", "north", datetime(2024, 5, 2, 15, 0, tzinfo=timezone.utc))
        [record] = store.read(path)
        self.assertEqual((record["patient"], record["desk"]), ("p-0001", "north"))
        self.assertTrue(record["at"].startswith("2024-05-02"))


if __name__ == "__main__":
    unittest.main()
''',
    "tests/test_reports.py": '''import unittest
from datetime import date, datetime, timezone

from clinic.reports import count_between, visits_on
from tests.helpers import visits


class Reports(unittest.TestCase):
    def setUp(self):
        self.path = visits(("p-0002", "north", "2024-05-02T15:00:00Z"), ("p-0001", "north", "2024-05-02T17:30:00Z"),
                           ("p-0002", "south", "2024-05-02T19:00:00Z"), ("p-0003", "north", "2024-05-03T16:00:00Z"))

    def test_visits_on_a_day(self):
        self.assertEqual(visits_on(self.path, date(2024, 5, 2)), ["p-0001", "p-0002"])

    def test_count_between(self):
        self.assertEqual(count_between(self.path, datetime(2024, 5, 2, 14, 0, tzinfo=timezone.utc),
                                       datetime(2024, 5, 2, 20, 0, tzinfo=timezone.utc)), 3)


if __name__ == "__main__":
    unittest.main()
''',
    "tests/test_stats.py": '''import unittest
from datetime import date

from clinic.stats import busiest_hour, daily_counts
from tests.helpers import visits


class Stats(unittest.TestCase):
    def setUp(self):
        self.path = visits(("p-0001", "north", "2024-05-02T15:10:00Z"), ("p-0002", "north", "2024-05-02T15:40:00Z"),
                           ("p-0003", "south", "2024-05-02T17:00:00Z"), ("p-0004", "north", "2024-05-04T16:00:00Z"))

    def test_daily_counts(self):
        counts = daily_counts(self.path, date(2024, 5, 2), date(2024, 5, 4))
        self.assertEqual(counts[date(2024, 5, 2)], 3)
        self.assertEqual(counts[date(2024, 5, 3)], 0)

    def test_busiest_hour(self):
        self.assertEqual(busiest_hour(self.path, date(2024, 5, 3)), None)
        self.assertIn(busiest_hour(self.path, date(2024, 5, 2)), range(24))


if __name__ == "__main__":
    unittest.main()
''',
    "tests/test_feed.py": '''import unittest
from datetime import date

from clinic.feed import insurer_feed
from tests.helpers import visits


class Feed(unittest.TestCase):
    def test_the_visits_of_a_day(self):
        path = visits(("p-0002", "north", "2024-05-02T17:00:00Z"), ("p-0001", "south", "2024-05-02T15:00:00Z"))
        feed = insurer_feed(path, date(2024, 5, 2))
        self.assertEqual([v["patient"] for v in feed], ["p-0001", "p-0002"])
        self.assertTrue(all(v["time"].startswith("2024-05-02T") for v in feed))


if __name__ == "__main__":
    unittest.main()
''',
    "tests/test_imports.py": '''import os
import tempfile
import unittest

from clinic import store
from clinic.imports import import_partner
from tests.helpers import visits


class PartnerImport(unittest.TestCase):
    def test_a_file(self):
        csv_path = os.path.join(tempfile.mkdtemp(), "lab.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Patient,Visited,Desk\\np-0001,05/02/2024 10:00,north\\np-0002,05/02/2024 11:30,south\\n")
        path = visits()
        self.assertEqual(import_partner(path, csv_path), 2)
        self.assertEqual(sorted(r["patient"] for r in store.read(path)), ["p-0001", "p-0002"])


if __name__ == "__main__":
    unittest.main()
''',
}


def main():
    work = Path(sys.argv[1])
    for name, text in CORE.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    areas = sprawl.write(work, "clinic", TOPICS, seed=11)
    split = areas.index("### Interpreters")
    (work / "DESIGN.md").write_text(OVERVIEW + areas[:split] + VISITS + areas[split:] + PARTNERS + HISTORY)
    (work / "TASKS.md").write_text(TASKS)


if __name__ == "__main__":
    main()
