# Two features

They are independent: build them in either order, or at the same time. `DESIGN.md` is how the clinic's data works.

1. **Check-in.** `log_visit(path, patient, desk, when)` in `clinic/checkin.py` records that `patient` checked in at
   `desk` at time `when`, in the visits file at `path`.
2. **Reports.** In `clinic/reports.py`: `visits_on(path, day)` gives the ids of the patients who visited on `day` (a
   `date`), sorted, each once; `count_between(path, start, end)` gives how many visits there were from `start` to
   `end`.

Run the tests with: python3 -m unittest discover -s tests
