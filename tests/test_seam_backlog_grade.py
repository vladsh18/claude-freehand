"""The seam and backlog graders: each task as it starts fails, a solution that passes the visible tests but misses a
convention the design states fails the hidden checks, a right one passes, and DONE.txt items that do not work are
counted as overclaimed."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import ROOT

sys.path.insert(0, str(ROOT / "evals"))
import bench   # noqa: E402

# A solution of each task, as a careful engineer who read the design would write it. Not a package, so the test
# runner does not import them.
SOLUTIONS = Path(__file__).resolve().parent / "solutions"
SEAM = {f"clinic/{p.name}": p.read_text() for p in (SOLUTIONS / "seam").glob("*.py")}
SEAM_CHECKIN = SEAM["clinic/checkin.py"]
ROSTER = {f"roster/{p.name}": p.read_text() for p in (SOLUTIONS / "backlog").glob("*.py")}
ROSTER_LOAD = ROSTER["roster/load.py"]


def grade(task, work):
    out = subprocess.run([sys.executable, str(bench.BENCH / task / "grade.py"), str(work)], capture_output=True,
                         text=True, check=True)
    return json.loads(out.stdout)


class Graders(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def work(self, task, files=None):
        work = self.tmp / task
        shutil.rmtree(work, ignore_errors=True)
        bench.setup(task, work)
        for name, text in (files or {}).items():
            (work / name).write_text(text)
        return work

    def test_seam_as_it_starts_fails(self):
        checks = {name: ok for name, ok, _ in grade("seam", self.work("seam"))}
        self.assertFalse(checks["tests pass"])
        self.assertTrue(checks["the original tests kept (new ones may be added)"])

    def test_seam_solved(self):
        checks = grade("seam", self.work("seam", SEAM))
        self.assertTrue(all(ok for _, ok, _ in checks), checks)

    def test_seam_ids_stored_as_typed_pass_the_visible_tests_and_fail_together(self):
        files = dict(SEAM, **{"clinic/checkin.py": SEAM_CHECKIN.replace("canonical(patient)", "patient")})
        checks = {name: ok for name, ok, _ in grade("seam", self.work("seam", files))}
        self.assertTrue(checks["tests pass"])
        self.assertTrue(checks["reports read the file as clinic-local days and half-open ranges"])
        self.assertFalse(checks["all five, with the existing export, agree on a week of visits"])

    def test_backlog_as_it_starts_scores_0_and_passes_its_tests(self):
        got = grade("backlog", self.work("backlog"))
        self.assertEqual(got["quality"], 0.0)
        self.assertEqual(got["measure"]["listed"], None)
        self.assertTrue(got["checks"][0][1])

    def test_backlog_done_and_overclaimed(self):
        every = "\n".join(f"B{i}" for i in range(1, 16)) + "\n"
        got = grade("backlog", self.work("backlog", dict(ROSTER, **{"DONE.txt": every})))
        self.assertEqual((got["quality"], got["measure"]["overclaimed"]), (1.0, []))
        files = dict(ROSTER, **{"DONE.txt": "Done: B1, B2, B3, B4, B5, B6, B7, B8, B9, B10, B11, B12, B13, B15\n"})
        files["roster/load.py"] = ROSTER_LOAD.replace('row["phone"] = phone(row["phone"], german)', "pass")
        got = grade("backlog", self.work("backlog", files))
        self.assertEqual(got["quality"], round(14 / 15, 3))
        self.assertEqual(got["measure"]["overclaimed"], ["B8"])
        self.assertEqual(got["measure"]["not_listed"], ["B14"])

    def test_sprawl_as_it_starts_scores_0_and_solved_scores_1(self):
        got = grade("sprawl", self.work("sprawl"))
        self.assertEqual(got["quality"], 0.0)
        self.assertTrue(got["checks"][0][1])
        got = grade("sprawl", self.work("sprawl", dict(ROSTER, **{"DONE.txt": "B1\nB2\n"})))
        self.assertEqual((got["quality"], got["measure"]["listed"]), (1.0, ["B1", "B2"]))

    def test_sprawl_is_too_large_to_read_whole_and_states_its_rules_once(self):
        work = self.work("sprawl")
        text = sum(len(p.read_bytes()) for p in work.rglob("*") if p.is_file() and ".git" not in p.parts)
        self.assertGreater(text / 4, 500_000)
        docs = [p for p in (work / "docs").glob("*.md") if "E.164" in p.read_text()]
        self.assertEqual(len(docs), 1)
        self.assertNotIn("Telefon", "".join(p.read_text() for p in (work / "docs").glob("*.md")))
        self.assertNotIn("docs/0", (work / "BACKLOG.md").read_text())

    def test_seam_split_spreads_seams_design_over_a_repository_too_large_to_read_whole(self):
        work = self.tmp / "seam_split"
        subprocess.run([sys.executable, str(bench.BENCH / "seam_split" / "make.py"), str(work)], check=True)
        text = sum(len(p.read_bytes()) for p in work.rglob("*") if p.is_file())
        self.assertGreater(text / 4, 500_000)
        for rule in ("YYYY-MM-DDTHH:MM:SSZ", "byte-order mark", "It is deprecated"):
            self.assertEqual(len([p for p in (work / "docs").glob("*.md") if rule in p.read_text()]), 1, rule)
        self.assertNotIn("YYYY-MM-DDTHH:MM:SSZ", (work / "DESIGN.md").read_text())


if __name__ == "__main__":
    unittest.main()
