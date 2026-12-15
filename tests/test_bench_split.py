"""A split bench task, offline: one fake agent per feature, each in its own worktree and branch, then the branches
merged in turn and the whole graded; a branch that conflicts is left out and counted."""
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from support import ROOT

sys.path.insert(0, str(ROOT / "evals"))
import bench   # noqa: E402
import cleanup   # noqa: E402
import run as ev   # noqa: E402

# A fake agent: writes the given solution files into its folder, and with FAKE_NOTE a file of the same name whose text
# is its own brief, so that every branch after the first conflicts in it.
FAKE = r'''#!/usr/bin/env python3
import json, os, shutil, sys
task = sys.argv[sys.argv.index("-p") + 1]
for f in os.listdir(os.environ["FAKE_SOLUTIONS"]):
    shutil.copy(os.path.join(os.environ["FAKE_SOLUTIONS"], f), os.path.join("clinic", f))
if os.environ.get("FAKE_NOTE"):
    open(os.path.join("clinic", "notes.py"), "w").write("# " + task[:40] + "\n")
print(json.dumps({"type": "result", "result": "Done: the feature is built and its test passes.", "is_error": False,
                  "num_turns": 1, "total_cost_usd": 0.1, "usage": {"input_tokens": 100}}))
'''


class Split(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = (cleanup.CLAUDE, cleanup.PROJECTS, cleanup.REGISTRY, cleanup.SCRATCH, cleanup.SNAPSHOTS,
                      dict(os.environ))
        cleanup.CLAUDE = self.tmp / "claude"
        cleanup.PROJECTS = cleanup.CLAUDE / "projects"
        cleanup.REGISTRY = self.tmp / "registry"
        cleanup.SCRATCH = self.tmp / "scratch"
        cleanup.SNAPSHOTS = self.tmp / "snapshots"
        fake = self.tmp / "fake-agent"
        fake.write_text(FAKE)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        ev.arm_names(f"fake={fake}")
        os.environ["FAKE_SOLUTIONS"] = str(ROOT / "tests" / "solutions" / "seam")
        # seam's own repository: the same features and grader as seam_split's, at a size a unit test can afford
        self.split = bench.SPLIT["seam_split"]
        bench.SPLIT["seam_split"] = ("seam", self.split[1])

    def tearDown(self):
        bench.SPLIT["seam_split"] = self.split
        cleanup.CLAUDE, cleanup.PROJECTS, cleanup.REGISTRY, cleanup.SCRATCH, cleanup.SNAPSHOTS, env = self.saved
        os.environ.clear()
        os.environ.update(env)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_every_feature_built_and_merged(self):
        row = bench.split_one("seam_split", "fake", 0, "opus")
        self.assertTrue(row["solved"], [c for c in row["details"] if not c[1]])
        self.assertEqual((row["features_alone"], row["conflicts"], row["overclaimed"]), (5, 0, False))
        self.assertEqual(row["api_usd"], 0.5)
        self.assertEqual([f["feature"] for f in row["features"]],
                         ["Check-in", "Reports", "Stats", "Insurer feed", "Partner import"])
        self.assertEqual(list(cleanup.REGISTRY.glob("*.json")), [])

    def test_branches_that_conflict_are_left_out_and_counted(self):
        os.environ["FAKE_NOTE"] = "1"
        row = bench.split_one("seam_split", "fake", 0, "opus")
        self.assertEqual(row["conflicts"], 4)
        self.assertEqual(sorted(row["conflicted"]), [f"peer-{i}" for i in range(2, 6)])
        self.assertTrue(all(files == ["clinic/notes.py"] for files in row["conflicted"].values()))
        self.assertIn("4 branch(es) in conflict", bench.table([row], ["fake"]))


if __name__ == "__main__":
    unittest.main()
