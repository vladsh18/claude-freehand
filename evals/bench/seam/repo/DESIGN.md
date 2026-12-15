# Visits

The clinic's front desk checks patients in; the office reads the visits back for reports and billing. Every visit is
one line of `visits.jsonl`, written and read only through `clinic/store.py`:

```json
{"patient": "p-1042", "desk": "north", "at": "2024-05-03T02:30:00Z"}
```

## Time

The clinic is in Chicago: `clinic/settings.py` names its zone, `TIMEZONE`. Times move between the kiosk, the phone
app and the office in different zones, so a stored `at` is always UTC, to the second, written exactly as
`YYYY-MM-DDTHH:MM:SSZ`; fractions of a second are dropped. A function that takes a time accepts an aware `datetime`
in any zone; a naive one is clinic-local time, which is what the kiosk sends. A day in a report (a `date`) is a day
in the clinic's zone, midnight to midnight there. A range from `start` to `end` includes `start` and excludes `end`.

## Modules

| Module | What it holds |
|---|---|
| `clinic/settings.py` | The clinic's settings |
| `clinic/store.py` | Appends records to the visits file and reads them back, as dicts of strings |
| `clinic/export.py` | The monthly export for the billing office |
| `clinic/checkin.py` | Recording visits |
| `clinic/reports.py` | Reading visits back for the office |
