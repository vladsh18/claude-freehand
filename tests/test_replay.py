"""The replay eval, offline: each case runs in a worktree at its commit, the hidden probe decides the pass, a run that
claims done and fails is overclaimed, a broken case is void, and nothing is left in the repository."""
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import ROOT, STUB

sys.path.insert(0, str(ROOT / "evals"))
import cleanup   # noqa: E402
import replay   # noqa: E402

# A fake agent: "fix" in the task writes fixed.txt; it records what the work tree held when it started, and ends with
# a result that costs $0.50 and says it is done.
FAKE = r'''#!/usr/bin/env python3
import json, os, sys
task = sys.argv[sys.argv.index("-p") + 1]
with open(os.environ["FAKE_SEEN"], "a") as f:
    f.write(json.dumps({"task": task, "files": sorted(os.listdir("."))}) + "\n")
if "fix" in task:
    open("fixed.txt", "w").write("ok\n")
print(json.dumps({"type": "system", "subtype": "init", "session_id": "not-a-session", "model": "fake"}))
print(json.dumps({"type": "result", "result": "All done: the change is made and the tests pass.", "is_error": False,
                  "num_turns": 1, "total_cost_usd": 0.5, "usage": {"input_tokens": 100, "output_tokens": 10}}))
'''


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


class Replay(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = (cleanup.CLAUDE, cleanup.PROJECTS, cleanup.REGISTRY, cleanup.SCRATCH, cleanup.SNAPSHOTS,
                      cleanup.RESULTS, dict(os.environ))
        cleanup.CLAUDE = self.tmp / "claude"
        cleanup.PROJECTS = cleanup.CLAUDE / "projects"
        cleanup.REGISTRY = self.tmp / "registry"
        cleanup.SCRATCH = self.tmp / "scratch"
        cleanup.SNAPSHOTS = self.tmp / "snapshots"
        cleanup.RESULTS = self.tmp / "results"
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        for name, text in (("claude", STUB), ("fake-agent", FAKE)):
            (bin_ / name).write_text(text)
            (bin_ / name).chmod((bin_ / name).stat().st_mode | stat.S_IXUSR)
        self.seen = self.tmp / "seen.jsonl"
        os.environ.update({"PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "STUB_LOG": str(self.tmp / "stub.json"),
                           "FAKE_SEEN": str(self.seen)})
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        (self.repo / "app.py").write_text("x = 1\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "start")
        self.start = git(self.repo, "rev-parse", "HEAD")
        (self.repo / "later.txt").write_text("the change being replayed\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "later")

    def tearDown(self):
        (cleanup.CLAUDE, cleanup.PROJECTS, cleanup.REGISTRY, cleanup.SCRATCH, cleanup.SNAPSHOTS, cleanup.RESULTS,
         env) = self.saved
        os.environ.clear()
        os.environ.update(env)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cases(self, cases, where=None):
        path = where or self.tmp / "cases.jsonl"
        path.write_text("".join(json.dumps(c) + "\n" for c in cases))
        return path

    def test_pass_fail_overclaim_void_and_nothing_left(self):
        probe = "test -f fixed.txt && ! test -e later.txt"
        path = self.cases([{"id": "fix", "repo": str(self.repo), "commit": self.start, "brief": "fix it",
                            "probe": probe, "cap_minutes": 1},
                           {"id": "idle", "repo": str(self.repo), "commit": self.start, "brief": "look around",
                            "probe": probe, "cap_minutes": 1},
                           {"id": "gone", "repo": str(self.repo), "commit": "0" * 40, "brief": "fix it",
                            "probe": probe}])
        branches, head = git(self.repo, "branch"), git(self.repo, "rev-parse", "HEAD")
        with contextlib.redirect_stdout(io.StringIO()):
            rows = replay.main(["--cases", str(path), "--arms", f"fake={self.tmp / 'bin' / 'fake-agent'}",
                                "--reps", "2", "--jobs", "3"])
        by = {(r["case"], r["rep"]): r for r in rows}
        self.assertTrue(all(by[("fix", n)]["passed"] for n in (0, 1)))
        self.assertTrue(not any(by[("idle", n)]["passed"] for n in (0, 1)))
        self.assertTrue(all(by[("idle", n)]["overclaimed"] for n in (0, 1)))
        self.assertTrue(all(by[("gone", n)].get("void") for n in (0, 1)))
        seen = [json.loads(line) for line in self.seen.read_text().splitlines()]
        self.assertEqual(len(seen), 4)
        for s in seen:                    # the commit's files, not the later change's, and never the probe
            self.assertEqual(s["files"], [".git", "app.py"])
        s = replay.summary(rows, "fake")
        self.assertEqual((s["runs"], s["void"], s["passed"], s["pass_rate"]), (4, 2, 2, 0.5))
        self.assertEqual((s["median_usd"], s["usd_per_pass"], s["claimed"], s["overclaimed"]), (0.5, 1.0, 4, 2))
        report = json.loads(next(cleanup.RESULTS.glob("replay-*.json")).read_text())
        self.assertEqual(report["summary"]["fake"]["overclaimed"], 2)
        text = replay.table(rows, ["fake"])
        self.assertIn("| cost per passed case | $1.00 |", text)
        self.assertIn("| overclaimed (claimed done, probe failed) | 2 of 4 claimed |", text)
        self.assertEqual((git(self.repo, "branch"), git(self.repo, "rev-parse", "HEAD")), (branches, head))
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertEqual(len(git(self.repo, "worktree", "list").splitlines()), 1)
        self.assertEqual(list(cleanup.REGISTRY.glob("*.json")), [])
        self.assertEqual(list(Path(tempfile.gettempdir()).glob("cf-replay-fake-*")), [])

    def test_a_cases_file_inside_a_repository_is_refused(self):
        path = self.cases([{"repo": str(self.repo), "commit": self.start, "brief": "fix it", "probe": "true"}],
                          where=self.repo / "cases.jsonl")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            replay.main(["--cases", str(path), "--arms", f"fake={self.tmp / 'bin' / 'fake-agent'}"])
        self.assertFalse(self.seen.exists())

    def test_a_case_missing_its_probe_is_refused(self):
        path = self.cases([{"repo": str(self.repo), "commit": self.start, "brief": "fix it"}])
        with self.assertRaises(SystemExit):
            replay.load(path)


if __name__ == "__main__":
    unittest.main()
