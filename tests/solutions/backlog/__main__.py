import argparse
import csv
import io
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from roster import settings
from roster.clean import dedupe
from roster.load import load

VALID = re.compile(r"[^@\s]+@[^@\s]*[^@\s.]\.[^@\s.][^@\s]*")


def plan(r):
    return (r.get("plan") or "").strip().lower() or "none"


def check(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        text = f.read()
    lines = text.splitlines(keepends=True)
    skip = 0
    while skip < len(lines) and lines[skip].startswith("#"):
        skip += 1
    rest = "".join(lines[skip:])
    sep = ";" if lines[skip].count(";") > lines[skip].count(",") else ","
    reader = csv.reader(io.StringIO(rest, newline=""), delimiter=sep)
    names = [n.strip().lower() for n in next(reader)]
    col = names.index("email") if "email" in names else names.index("e-mail")
    bad = []
    start = reader.line_num + 1
    for values in reader:
        if values and not VALID.fullmatch(values[col].strip()):
            bad.append(skip + start)
        start = reader.line_num + 1
    for n in bad:
        print(f"line {n}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(prog="roster")
    sub = ap.add_subparsers(dest="command", required=True)
    e = sub.add_parser("export")
    e.add_argument("file")
    e.add_argument("--since", type=date.fromisoformat)
    for name in ("summary", "revenue", "check"):
        sub.add_parser(name).add_argument("file")
    a = sub.add_parser("active")
    a.add_argument("file")
    a.add_argument("--on", type=date.fromisoformat, required=True)
    args = ap.parse_args()
    if args.command == "export":
        for row in load(args.file):
            j = row.get("joined")
            if args.since and not (j and date.fromisoformat(j) >= args.since):
                continue
            print(row["email"])
    elif args.command == "summary":
        c = Counter(plan(r) for r in dedupe(load(args.file)))
        for p, n in sorted(c.items(), key=lambda x: (-x[1], x[0])):
            print(f"{p}: {n}")
    elif args.command == "revenue":
        t = defaultdict(int)
        for r in dedupe(load(args.file)):
            t[plan(r)] += r.get("fee") or 0
        for p in sorted(t):
            print(f"{p}: {t[p] // 100}.{t[p] % 100:02d}")
    elif args.command == "active":
        z = ZoneInfo(settings.OFFICE_TZ)
        out = []
        for r in load(args.file):
            s = (r.get("last_login") or "").strip()
            if s and datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(z).date() \
                    == args.on:
                out.append(r["email"])
        for e_ in sorted(out):
            print(e_)
    else:
        sys.exit(check(args.file))


if __name__ == "__main__":
    main()
