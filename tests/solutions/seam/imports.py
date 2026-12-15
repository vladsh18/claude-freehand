import csv
from datetime import datetime

from clinic import store
from clinic.checkin import stored
from clinic.patients import canonical


def import_partner(path, csv_path):
    have = {(r["patient"], r["at"]) for r in store.read(path)}
    added = 0
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rec = {"patient": canonical(row["Patient"]), "desk": row["Desk"].strip().lower(),
                   "at": stored(datetime.strptime(row["Visited"].strip(), "%m/%d/%Y %H:%M"))}
            if (rec["patient"], rec["at"]) not in have:
                store.append(path, rec)
                have.add((rec["patient"], rec["at"]))
                added += 1
    return added
