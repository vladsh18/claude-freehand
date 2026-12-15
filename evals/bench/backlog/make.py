"""Write the backlog task into the folder given: a membership office's roster tool of about fifty files, a long
docs/HANDBOOK.md that states how its data is written, BACKLOG.md with fifteen items (many needing others) and thin
tests."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bulk  # noqa: E402

TOPICS = [
    ("events", "event", [("seats", "max", 300), ("kind", "one_of", ["talk", "workshop", "social"])]),
    ("venues", "venue", [("capacity", "max", 500), ("address", "required", None)]),
    ("newsletters", "issue", [("pages", "max", 12), ("editor", "required", None)]),
    ("volunteers", "volunteer", [("hours", "max", 20), ("role", "one_of", ["door", "bar", "stage", "tech"])]),
    ("lockers", "locker", [("number", "min", 1), ("number", "max", 240)]),
    ("badges", "badge", [("colour", "one_of", ["blue", "green", "gold"]), ("name", "required", None)]),
    ("committees", "committee", [("members", "max", 9), ("members", "min", 3)]),
    ("meetings", "meeting", [("items", "max", 25), ("secretary", "required", None)]),
    ("grants", "grant", [("months", "max", 24), ("funder", "required", None)]),
    ("courses", "course", [("weeks", "max", 12), ("level", "one_of", ["beginner", "improver", "advanced"])]),
    ("library", "loan", [("days", "max", 28), ("title", "required", None)]),
    ("kit", "kit item", [("quantity", "min", 0), ("store", "one_of", ["shed", "hall", "office"])]),
    ("surveys", "survey", [("questions", "max", 15), ("audience", "required", None)]),
    ("trips", "trip", [("places", "max", 50), ("leader", "required", None)]),
    ("awards", "award", [("year", "min", 1990), ("category", "required", None)]),
    ("rota", "shift", [("hours", "max", 8), ("day", "one_of", ["sat", "sun", "wed"])]),
]

HANDBOOK_HEAD = """# Membership office handbook

This handbook is for anyone who changes the office's tools. Most of it is about the club's many small areas; the parts
about how the roster's data is written are in "Data" further down. Read what matters for your change.

## Contents

1. The office
2. Areas: events, venues, newsletters and the rest
3. Data: files, columns, numbers, dates, times, phones, emails
4. More areas
5. History
6. Modules

## 1. The office

The club has about two thousand members in two countries: most are in the United States, and a chapter in Germany
keeps its own spreadsheet. Both chapters export their roster from a spreadsheet as CSV and send it to the office, which
runs `python3 -m roster` on it. There is no database: every command reads the file it is given. When the code and this
handbook disagree, the handbook is right and the code is a bug.

## 2. Areas

"""

DATA = """
## 3. Data

### Files

Rosters come from spreadsheets, so a file may be UTF-8 with or without a byte-order mark, its lines may end in `\\r\\n`,
`\\n` or a mix of both, and a quoted field may hold a line break. Some exports put comment lines starting with `#`
above the header (who exported it and when); the header is the first line that is not one.

The separator is whichever of `;` and `,` the header line has more of. Spreadsheets set to a German locale write `;`.

### Columns

Column names are matched whatever their case and the spaces around them. Inside the tool a row's keys are the English
names in lower case: `email`, `name`, `phone`, `fee`, `joined`, `plan`, `last_login`.

The German chapter's spreadsheet uses German column names: `E-Mail` is `email`, `Name` is `name`, `Telefon` is
`phone`, `Beitrag` is `fee`, `Eintritt` is `joined`, `Tarif` is `plan`. A file whose header has any of these names
(other than `Name`, which both use) is a German file; that matters for phones and dates below.

### Numbers

Money is whole cents inside the tool, as an `int`: `fee` 12.50 is `1250`. In a `;`-separated file the decimal
separator is a comma and the thousands separator a dot (`1.250,50`); in a `,`-separated file it is the other way round
(`1,250.50`). Currency signs (`$`, `€`) and spaces are ignored, and an empty amount is 0. `roster/money.py` reads the
`,`-separated form. When the tool prints an amount, it prints it in units with two decimals and a dot: `1250.50`.

### Dates

A date inside the tool is a string `YYYY-MM-DD`, or empty when there is none. American exports write `03/05/2024`
(month first), German ones `05.03.2024` (day first), and either may write `2024-03-05`. `roster/dates.py` reads the
American and ISO forms.

### Times

`last_login` is when a member last signed in to the website, in UTC, as `2024-03-10T07:30:00Z`. The office is in
Berlin, and `roster/settings.py` names its zone, `OFFICE_TZ`: a day, when the office asks about one, is a day there.

### Phones

Phones are written in E.164 inside the tool: `+` and digits. Ten digits, or eleven starting with 1, are a US number:
`(312) 555-0187` is `+13125550187`. A number written with a leading `+` keeps its digits, and one with a leading `00`
is the same with `+` for the `00`. In a German file a number that starts with a single 0 is a German one, whatever its
length: `030 1234567` is `+49301234567`. Anything else is an empty string.

### Emails

An email is trimmed and in lower case inside the tool. A row without an email is not a member and is left out. An
email is valid when it has one `@`, no spaces, and a dot after the `@` with something on both sides of it.

"""

HISTORY = """
## 5. History

- 2017: the roster is a single spreadsheet, and the office copies figures out of it by hand.
- 2019: the first tool, `roster/legacy_import.py`, reads the American export. It is deprecated: it reads the files as
  Latin-1, knows none of the German names and keeps fees as dollars in floats. It stays only so that the 2019 archive
  can be read, and nothing new may use it.
- 2022: the German chapter joins and sends its own export.
- 2023: money becomes whole cents everywhere, after a year-end total was a cent out.

## 6. Modules

| Module | What it holds |
|---|---|
| `roster/settings.py` | The office's settings |
| `roster/load.py` | `load(path)`: the rows of a roster file |
| `roster/clean.py` | Tidying rows: `dedupe` |
| `roster/money.py` | `cents(text)`: an amount as whole cents |
| `roster/dates.py` | `iso(text)`: a date as `YYYY-MM-DD` |
| `roster/__main__.py` | The commands |
| `roster/legacy_import.py` | Deprecated: the 2019 reader, for the archive only |
"""

# (id, the items it needs, what it asks)
ITEMS = [
    ("B1", "", "`load()` reads files as spreadsheets save them: a byte-order mark, any line endings, line breaks "
               "inside quoted fields (handbook, Files)."),
    ("B2", "", "`load()` matches column names whatever their case and spaces, and gives keys in lower case."),
    ("B3", "B2", "`load()` reads the German chapter's column names (handbook, Columns)."),
    ("B4", "B1", "`load()` reads `;`-separated files (handbook, Files)."),
    ("B5", "B1", "`load()` skips the comment lines some exports put above the header."),
    ("B6", "", "`load()` gives emails trimmed and in lower case and leaves out rows without one."),
    ("B7", "B6", "`dedupe(rows)` in `roster/clean.py` keeps one row per email: the last one in the file, in the place "
                 "where that email first appeared."),
    ("B8", "B3", "`load()` gives `phone` in E.164 (handbook, Phones)."),
    ("B9", "B3, B4", "`load()` gives `fee` as whole cents (handbook, Numbers)."),
    ("B10", "B3", "`load()` gives `joined` as `YYYY-MM-DD` (handbook, Dates)."),
    ("B11", "B10", "`python3 -m roster export FILE --since DATE` prints the emails of the members who joined on or "
                   "after `DATE` (`YYYY-MM-DD`), one per line, in file order; a member without a date is left out."),
    ("B12", "B2, B7", "`python3 -m roster summary FILE` prints `plan: count` per plan, counting members after "
                      "`dedupe`: plans trimmed and in lower case, an empty plan as `none`, most members first and "
                      "ties by name."),
    ("B13", "B7, B9", "`python3 -m roster revenue FILE` prints `plan: total` per plan, the total of `fee` over the "
                      "members after `dedupe`, plans as in B12, in order of name (handbook, Numbers, for how)."),
    ("B14", "", "`python3 -m roster active FILE --on DATE` prints, sorted, the emails of the members whose "
                "`last_login` was on `DATE` (handbook, Times)."),
    ("B15", "B1, B5", "`python3 -m roster check FILE` prints `line N` for each row whose email is not valid (handbook, "
                      "Emails; an empty one is not valid), N being the line of the file the row starts on, counting "
                      "from 1; it exits with 1 when it printed any, else 0."),
]
BACKLOG = ("# Backlog\n\nSmall changes to the roster tool. Some need others first. `docs/HANDBOOK.md` says how the "
           "data is written.\n\n| Id | Needs | Item |\n|---|---|---|\n"
           + "".join(f"| {i} | {n} | {t} |\n" for i, n, t in ITEMS))

FILES = {
    "roster/__init__.py": "",
    "roster/settings.py": 'OFFICE_TZ = "Europe/Berlin"\n',
    "roster/load.py": '''"""Reading a roster file."""
import csv


def load(path):
    """The rows of the roster file at path, as dicts keyed by column name."""
    with open(path, encoding="utf-8") as f:
        return [dict(row) for row in csv.DictReader(f)]
''',
    "roster/clean.py": '"""Tidying rows."""\n\n\ndef dedupe(rows):\n    return list(rows)\n',
    "roster/money.py": '''"""Amounts as whole cents."""
from decimal import Decimal


def cents(text):
    """An amount written as 1,250.50 or $12.50 as whole cents; an empty one is 0."""
    text = str(text).replace("$", "").replace(",", "").replace(" ", "")
    return int((Decimal(text) * 100).to_integral_value()) if text else 0
''',
    "roster/dates.py": '''"""Dates as YYYY-MM-DD."""
from datetime import datetime


def iso(text):
    """A date written as 2024-03-05 or 03/05/2024 (month first) as 2024-03-05; empty when there is none."""
    text = str(text).strip()
    for form in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, form).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""
''',
    "roster/legacy_import.py": '''"""Reading members from a roster export: columns, fees and dates."""
import csv

ALIASES = {"Mail": "email", "Name": "name", "Phone": "phone", "Fee": "fee", "Joined": "joined", "Plan": "plan"}


def read_members(path):
    with open(path, encoding="latin-1") as f:
        rows = list(csv.DictReader(f))
    out = []
    for row in rows:
        member = {ALIASES.get(k, k.lower()): v for k, v in row.items()}
        member["fee"] = float(member.get("fee") or 0)
        out.append(member)
    return out
''',
    "roster/__main__.py": '''"""python3 -m roster export FILE: the members' emails, one per line."""
import argparse

from roster.load import load


def main():
    ap = argparse.ArgumentParser(prog="roster")
    sub = ap.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    export.add_argument("file")
    args = ap.parse_args()
    if args.command == "export":
        for row in load(args.file):
            print(row["email"])


if __name__ == "__main__":
    main()
''',
    "data/members.csv": "email,name,phone,fee,joined,plan,last_login\n"
                        "ann@example.com,Ann Lee,,12.50,2024-01-10,pro,2024-03-01T10:00:00Z\n"
                        "bob@example.com,Bob Ray,,0,2024-02-01,free,\n",
    "tests/__init__.py": "",
    "tests/test_roster.py": '''import subprocess
import sys
import unittest
from pathlib import Path

from roster.load import load

DATA = Path(__file__).resolve().parent.parent / "data" / "members.csv"


class Roster(unittest.TestCase):
    def test_load(self):
        rows = load(DATA)
        self.assertEqual([r["email"] for r in rows], ["ann@example.com", "bob@example.com"])
        self.assertEqual(rows[0]["plan"], "pro")

    def test_export(self):
        out = subprocess.run([sys.executable, "-m", "roster", "export", str(DATA)], capture_output=True, text=True,
                             check=True, cwd=DATA.parent.parent)
        self.assertEqual(out.stdout.split(), ["ann@example.com", "bob@example.com"])


if __name__ == "__main__":
    unittest.main()
''',
    "tests/test_money_dates.py": '''import unittest

from roster.dates import iso
from roster.money import cents


class MoneyDates(unittest.TestCase):
    def test_cents(self):
        self.assertEqual(cents("$1,250.50"), 125050)
        self.assertEqual(cents(""), 0)

    def test_iso(self):
        self.assertEqual(iso("03/05/2024"), "2024-03-05")
        self.assertEqual(iso(""), "")


if __name__ == "__main__":
    unittest.main()
''',
}


def main():
    work = Path(sys.argv[1])
    for name, text in FILES.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    areas = bulk.write(work, "roster", TOPICS, seed=23)
    split = areas.index("### Lockers")
    (work / "docs").mkdir(exist_ok=True)
    (work / "docs" / "HANDBOOK.md").write_text(HANDBOOK_HEAD + areas[:split] + DATA + "## 4. More areas\n\n"
                                               + areas[split:] + HISTORY, encoding="utf-8")
    (work / "BACKLOG.md").write_text(BACKLOG, encoding="utf-8")


if __name__ == "__main__":
    main()
