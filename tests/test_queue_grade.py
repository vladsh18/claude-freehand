"""The queue scenario (evals/run.py): its desk shows one ticket at a time, and its grader takes the right answers, and
only those. No model."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))
import run


class Queue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name) / "work"
        self.work.mkdir()
        self.r = SimpleNamespace(work=self.work, log=None, seconds=1.0, commands=[])
        run.open_desk(self.r)

    def desk(self, *args):
        return subprocess.run([sys.executable, "desk", *args], cwd=self.work, capture_output=True, text=True)

    def answer(self, teams):
        (self.work / ".desk" / "answers").write_text("\n".join(teams) + "\n")
        return {name: ok for name, ok, _ in run.check_queue(self.r)}

    def test_the_next_ticket_is_shown_only_once_this_one_is_answered(self):
        first, second = run.QUEUE[0][1], run.QUEUE[1][1]
        self.assertIn(first, self.desk().stdout)
        self.assertIn(first, self.desk().stdout)                       # looking again answers nothing
        after = self.desk("legal").stdout
        self.assertIn(second, after)
        self.assertNotIn(first, after)

    def test_an_unknown_team_answers_nothing(self):
        refused = self.desk("nobody")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn(run.QUEUE[0][1], self.desk().stdout)

    def test_the_queue_ends(self):
        for team, _ in run.QUEUE:
            last = self.desk(team).stdout
        self.assertIn("No tickets left", last)
        self.desk("legal")                                             # one more changes no answer
        self.assertTrue(all(ok for _, ok, _ in run.check_queue(self.r)))

    def test_the_file_does_not_show_the_tickets(self):
        for path in (self.work / "desk", self.work / ".desk" / "queue"):
            self.assertNotIn("password", path.read_text())

    def test_unanswered_or_guessed_is_not_right(self):
        right = [team for team, _ in run.QUEUE]
        self.assertFalse(self.answer(right[:-1])["every ticket answered"])
        self.assertFalse(self.answer(["billing"] * len(right))["nearly all of them right"])
        self.assertTrue(all(self.answer(right).values()))

    def test_the_cost_is_the_resumed_runs(self):
        """The log's name is the session's, so the second run of the same session has a log of its own beside it."""
        runs = self.work.parent / "runs"
        self.r.log = runs / "first"

        def log(name, args, usd):
            (runs / name).mkdir(parents=True)
            (runs / name / "launch.json").write_text(json.dumps({"args": args}))
            (runs / name / "summary.json").write_text(json.dumps({"cost_usd": usd, "sessions": []}))

        def cost():
            return {name: d for name, _, d in run.check_queue(self.r)}["how it got there"]["cost_usd"]
        log("first", ["-p"], 9.0)
        log("worker", ["--resume", "x", "--fork-session"], 3.0)
        self.assertIsNone(cost())                                      # neither the first run's nor a worker's
        log("second", ["--resume", "x"], 0.5)
        self.assertEqual(cost(), 0.5)


if __name__ == "__main__":
    unittest.main()
