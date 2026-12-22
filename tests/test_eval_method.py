"""How the evals compare arms: the order runs start in, which version each arm was, and paired per-task ratios."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import ROOT

sys.path.insert(0, str(ROOT / "evals"))
import baseline   # noqa: E402
import bench   # noqa: E402
import paired   # noqa: E402
import run   # noqa: E402


class Order(unittest.TestCase):
    def test_every_run_once_and_the_arms_of_a_task_start_together(self):
        tasks, arms = [f"t{i}" for i in range(8)], ["a", "b", "c"]
        jobs = run.queue(tasks, arms, 2, seed=1)
        self.assertEqual(sorted(jobs), sorted((t, a, r) for t in tasks for a in arms for r in range(2)))
        for i in range(0, len(jobs), 3):
            self.assertEqual(len({(t, r) for t, _, r in jobs[i:i + 3]}), 1)

    def test_no_arm_always_starts_first_and_a_seed_repeats_the_order(self):
        jobs = run.queue([f"t{i}" for i in range(20)], ["a", "b"], 1, seed=1)
        self.assertEqual({a for _, a, _ in jobs[::2]}, {"a", "b"})
        self.assertEqual(jobs, run.queue([f"t{i}" for i in range(20)], ["a", "b"], 1, seed=1))


class Versions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.copy = Path(folder.name).resolve() / "copy"
        for d in ("bin", "share"):
            (self.copy / d).mkdir(parents=True)
        self.launcher = self.copy / "bin" / "claude-freehand"
        self.launcher.write_text("#!/bin/sh\n")
        self.launcher.chmod(0o755)
        (self.copy / "share" / "prompt.md").write_text("one\n")
        run.git_init(self.copy)
        self.addCleanup(run.ARMS.pop, "copy", None)
        run.arm_names(f"copy={self.launcher}")

    def test_the_commit_and_whether_it_was_changed_since(self):
        head = subprocess.run(["git", "-C", str(self.copy), "rev-parse", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
        clean = run.arm_version("copy")
        self.assertEqual((clean["commit"], clean["changed"]), (head, False))
        (self.copy / "share" / "prompt.md").write_text("two\n")
        changed = run.arm_version("copy")
        self.assertEqual((changed["commit"], changed["changed"]), (head, True))
        self.assertNotEqual(clean["files"], changed["files"])                  # two uncommitted copies tell apart

    def test_claude_code_itself_has_no_commit(self):
        self.assertNotIn("commit", run.arm_version("claude-clean"))


class Efforts(unittest.TestCase):
    def setUp(self):
        self.addCleanup(run.ARMS.update, dict(run.ARMS))
        self.addCleanup(run.EFFORTS.clear)

    def test_an_arm_may_have_an_effort_of_its_own(self):
        self.assertEqual(run.arm_names("claude-freehand,mid=claude-freehand@medium,plain=claude-clean@low"),
                         ["claude-freehand", "mid", "plain"])
        self.assertEqual(run.ARMS["mid"], run.ARMS["claude-freehand"])
        self.assertEqual(run.ARMS["plain"], run.ARMS["claude-clean"])
        self.assertEqual([run.arm_version(a)["effort"] for a in ("claude-freehand", "mid", "plain")],
                         ["high", "medium", "low"])

    def test_an_effort_without_a_name_is_in_the_arms_name(self):
        self.assertEqual(run.arm_names("claude-clean@low"), ["claude-clean@low"])
        self.assertEqual(run.ARMS["claude-clean@low"], run.ARMS["claude-clean"])
        self.assertEqual(run.arm_version("claude-clean@low")["effort"], "low")
        self.assertEqual(paired.base_of(["a", "claude-clean@low"]), "claude-clean@low")

    def test_a_path_with_an_at_sign_is_a_path(self):
        run.arm_names("copy=/tmp/a@b/claude-freehand")
        self.assertTrue(run.ARMS["copy"][0].endswith("/tmp/a@b/claude-freehand"))
        self.assertEqual(run.arm_version("copy")["effort"], "high")

    def test_the_agent_is_started_with_it(self):
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "fake"
            fake.write_text("#!/bin/sh\necho \"$@\" > args.txt\n")
            fake.chmod(0o755)
            run.arm_names(f"slow={fake}@low")
            footprint = type("Footprint", (), {"saw": lambda self, events: None})()
            run.agent("slow", Path(d), Path(d), "task", "opus", footprint, 30, 0)
            self.assertIn("--effort low", (Path(d) / "args.txt").read_text())


def row(task, arm, usd, seconds=10.0, rep=0, **more):
    return {"task": task, "arm": arm, "rep": rep, "api_usd": usd, "seconds": seconds, "input_tokens": 1000, **more}


class Paired(unittest.TestCase):
    def test_the_same_saving_on_a_cheap_and_a_dear_task_counts_the_same(self):
        rows = [row("cheap", "a", 0.05), row("cheap", "base", 0.10), row("dear", "a", 20.0), row("dear", "base", 10.0)]
        self.assertAlmostEqual(paired.compare(rows, "a", "base", "api_usd")["ratio"], 1.0)

    def test_the_interval_is_students_t_over_the_tasks(self):
        rows = [r for t, x in (("t1", 0.5), ("t2", 0.6), ("t3", 0.8)) for r in (row(t, "a", x), row(t, "base", 1.0))]
        c = paired.compare(rows, "a", "base", "api_usd")
        # logs: -0.6931, -0.5108, -0.2231: mean -0.4757, sd 0.2370, se 0.1368; t(0.975, 2) = 4.303
        self.assertAlmostEqual(c["ratio"], 0.6214, places=3)
        self.assertAlmostEqual(c["low"], 0.3449, places=2)
        self.assertAlmostEqual(c["high"], 1.1197, places=2)
        self.assertAlmostEqual(c["t"], -3.477, places=2)
        self.assertEqual(c["tasks"], 3)

    def test_repetitions_are_averaged_within_their_task_first(self):
        rows = [row("t1", "a", 1.0, rep=0), row("t1", "a", 4.0, rep=1), row("t1", "base", 2.0), row("t2", "a", 1.0),
                row("t2", "base", 1.0)]
        c = paired.compare(rows, "a", "base", "api_usd")
        self.assertEqual((round(c["ratio"], 6), c["tasks"]), (1.0, 2))

    def test_a_task_without_a_value_on_both_sides_is_left_out_and_named(self):
        rows = [row("t1", "a", 1.0), row("t1", "base", 2.0), row("t2", "a", None), row("t2", "base", 2.0)]
        c = paired.compare(rows, "a", "base", "api_usd")
        self.assertEqual((c["ratio"], c["tasks"], c["left_out"], c["low"]), (0.5, 1, ["t2"], None))

    def test_a_run_stopped_at_its_cap_has_a_cost_but_no_time(self):
        rows = [row("t1", "a", 1.0), row("t1", "base", 2.0), row("t2", "a", 1.0, capped="time cap (20 min)"),
                row("t2", "base", 2.0)]
        self.assertEqual(paired.compare(rows, "a", "base", "seconds")["left_out"], ["t2"])
        self.assertEqual(paired.compare(rows, "a", "base", "api_usd")["tasks"], 2)

    def test_the_report_is_against_plain_claude_code_with_the_noisy_task_apart(self):
        rows = [r for t in ("t1", "t2", "speedup") for r in (row(t, "a", 1.0), row(t, "claude-clean", 2.0))]
        text = paired.table(rows, ["claude-clean", "a"])
        self.assertIn("a ÷ claude-clean", text)
        self.assertNotIn("claude-clean ÷", text)
        self.assertIn("cost, without speedup", text)
        self.assertIn("0.50", text)
        self.assertEqual(paired.table([r for r in rows if r["arm"] == "a"], ["a"]), "")


class Costs(unittest.TestCase):
    def test_a_run_without_a_cost_is_not_a_free_run(self):
        rows = [{"task": "seam", "arm": "a", "solved": True, "claimed": True, "overclaimed": False, "api_usd": usd,
                 "checks_passed": 1, "checks": 1, "seconds": 1, "input_tokens": 1, "not_local": []}
                for usd in (1.0, None)]
        s = bench.summary(rows, "a")
        self.assertEqual((s["unpriced"], s["usd_per_solved"]), (1, None))
        self.assertIn("1 run(s) without a cost", bench.table(rows, ["a"]))


class Baseline(unittest.TestCase):
    def test_the_arm_is_the_one_named(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "bench.json"
            f.write_text(json.dumps({"rows": [row("t1", "claude-clean", 2.0), row("t1", "claude-freehand", 2.0),
                                              row("t1", "next", 1.0)]}))
            self.assertEqual(baseline.ratios([f], "next")["cost"], {"t1": 2.0})
            self.assertEqual(baseline.ratios([f], "claude-freehand")["cost"], {"t1": 1.0})


if __name__ == "__main__":
    unittest.main()
