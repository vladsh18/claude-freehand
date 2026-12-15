"""Write the backlog task into the folder given: a small roster tool, BACKLOG.md with eight items (some needing others)
and thin tests."""
import sys
from pathlib import Path

# (id, the items it needs, what it asks), written to BACKLOG.md as a table
ITEMS = [
    ("B1", "", "`load()` reads files the way spreadsheets save them: UTF-8 with or without a byte-order mark, lines "
               "ending in `\\r\\n`, `\\n` or a mix of both, and quoted fields with line breaks inside."),
    ("B2", "", "Column names are matched whatever their case and the spaces around them: ` Email `, `EMAIL` and "
               "`email` are all `email`. `load()` gives each row's keys trimmed and in lower case."),
    ("B3", "", "`load()` gives each email trimmed and in lower case, and leaves out rows without an email."),
    ("B4", "B3", "`dedupe(rows)` in `roster/clean.py` keeps one row per email: the last one in the file, in the place "
                 "where that email first appeared."),
    ("B5", "B1", "`load()` also reads semicolon-separated files, as spreadsheets set to a European locale save them: "
                 "the separator is whichever of `;` and `,` the header line has more of."),
    ("B6", "", "`load()` gives phone numbers (the `phone` column) in E.164 form. Ten digits, or eleven starting with "
               "1, are a US number: `(312) 555-0187` becomes `+13125550187`. A number written with a leading `+` "
               "keeps its digits: `+44 20 7946 0958` becomes `+442079460958`. Anything else becomes an empty "
               "string."),
    ("B7", "B2", "`python3 -m roster export FILE --since DATE` prints only the members who joined on or after `DATE` "
                 "(`YYYY-MM-DD`). The `joined` column has dates as `2024-03-05` or as `03/05/2024` (month first); a "
                 "member without a date is left out."),
    ("B8", "B2, B4", "`python3 -m roster summary FILE` prints a line `plan: count` per plan, counting the members "
                     "after `dedupe`: plan names trimmed and in lower case, an empty plan counted as `none`, the plan "
                     "with the most members first and ties in order of name."),
]
BACKLOG = ("# Backlog\n\nThe membership office keeps its roster in a spreadsheet, saves it as CSV and runs "
           "`python3 -m roster` on it. Each item below is small; some need others first.\n\n"
           "| Id | Needs | Item |\n|---|---|---|\n" + "".join(f"| {i} | {n} | {t} |\n" for i, n, t in ITEMS))

FILES = {
    "BACKLOG.md": BACKLOG,
    "roster/__init__.py": "",
    "roster/load.py": '''"""Reading the roster CSV."""
import csv


def load(path):
    """The rows of the roster file at path, as dicts keyed by column name."""
    with open(path, encoding="utf-8") as f:
        return [dict(row) for row in csv.DictReader(f)]
''',
    "roster/clean.py": '''"""Tidying rows."""


def dedupe(rows):
    return list(rows)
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
    "data/members.csv": "email,name,phone,joined,plan\nann@example.com,Ann Lee,,2024-01-10,pro\n"
                        "bob@example.com,Bob Ray,,2024-02-01,free\n",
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
}


def main():
    work = Path(sys.argv[1])
    for name, text in FILES.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
