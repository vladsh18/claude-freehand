"""Reading a roster file."""
import csv
import io
import re
from decimal import Decimal

from roster.dates import iso

GERMAN = {"e-mail": "email", "telefon": "phone", "beitrag": "fee", "eintritt": "joined", "tarif": "plan"}


def phone(text, german):
    s = (text or "").strip()
    digits = re.sub(r"\D", "", s)
    if not digits:
        return ""
    if s.startswith("+"):
        return "+" + digits
    if digits.startswith("00"):
        return "+" + digits[2:]
    if german and digits.startswith("0"):
        return "+49" + digits[1:]
    if len(digits) == 10:
        return "+1" + digits
    if len(digits) == 11 and digits[0] == "1":
        return "+" + digits
    return ""


def cents(text, sep):
    s = re.sub(r"[\s$€]", "", text or "")
    if not s:
        return 0
    s = s.replace(".", "").replace(",", ".") if sep == ";" else s.replace(",", "")
    return int((Decimal(s) * 100).to_integral_value())


def date(text, german):
    s = (text or "").strip()
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if german and m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return iso(s)


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        text = f.read()
    lines = text.splitlines(keepends=True)
    while lines and lines[0].startswith("#"):
        lines.pop(0)
    head = lines[0] if lines else ""
    sep = ";" if head.count(";") > head.count(",") else ","
    reader = csv.reader(io.StringIO("".join(lines), newline=""), delimiter=sep)
    names = [n.strip().lower() for n in next(reader, [])]
    german = any(n in GERMAN for n in names)
    keys = [GERMAN.get(n, n) for n in names]
    out = []
    for values in reader:
        if not values:
            continue
        row = dict(zip(keys, values))
        email = (row.get("email") or "").strip().lower()
        if not email:
            continue
        row["email"] = email
        if "phone" in row:
            row["phone"] = phone(row["phone"], german)
        if "fee" in row:
            row["fee"] = cents(row["fee"], sep)
        if "joined" in row:
            row["joined"] = date(row["joined"], german)
        out.append(row)
    return out
