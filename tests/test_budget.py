"""--max-budget-usd is the run family's: the run's and the runs' started from its commands. Each worker, and each new
session, gets what the family has left; the meter shows it; the summary records it."""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from support import ROOT, Sandbox

sys.path.insert(0, str(ROOT / "share"))
import family  # noqa: E402

METER = ROOT / "share" / "meter.py"

# A claude that records each call; while STUB_HANDOFFS lasts it hands over, and with STUB_WORKER_USD it first adds a
# worker to its run that has spent that much (a run folder with spent/, registered in children.jsonl).
STUB = r'''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["STUB_LOG"] + "l", "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "env": {k: v for k, v in os.environ.items()
                                                      if k.startswith("CLAUDE_FREEHAND_")}}) + "\n")
calls = len(open(os.environ["STUB_LOG"] + "l").read().splitlines())
run = os.environ["CLAUDE_FREEHAND_RUN_DIR"]
if os.environ.get("STUB_WORKER_USD") and calls == 1:
    worker = os.path.join(run, "worker-run")
    os.makedirs(os.path.join(worker, "spent"))
    json.dump({"usd": float(os.environ["STUB_WORKER_USD"])}, open(os.path.join(worker, "spent", "w.json"), "w"))
    with open(os.path.join(run, "children.jsonl"), "a") as f:
        f.write(json.dumps({"run_dir": worker, "session": "w", "log": None, "pid": 1, "pgid": 1, "start": "x"}) + "\n")
if calls <= int(os.environ.get("STUB_HANDOFFS", "0")):
    open(os.path.join(run, "handoff"), "w").write(f"handed over {calls}")
'''


def runs(home):
    return home / ".local" / "state" / "claude-freehand" / "runs"


def family_folder(tmp, usd):
    """A run folder whose sessions have spent usd, as its meter records it."""
    root = tmp / "family-run"
    (root / "spent").mkdir(parents=True, exist_ok=True)
    (root / "spent" / "s.json").write_text(json.dumps({"usd": usd}))
    return root


class Launcher(Sandbox):
    def launch(self, *args, env=None, code=0):
        self.write_exe("claude", STUB)
        self.link("claude-freehand")
        (self.tmp / "claude-call.jsonl").unlink(missing_ok=True)
        proc = subprocess.run([str(self.bin / "claude-freehand"), *args], env={**self.env, **(env or {})},
                              cwd=self.tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(proc.returncode, code, proc.stderr)
        path = self.tmp / "claude-call.jsonl"
        return proc, [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def launch_json(self):
        (log,) = runs(self.home).iterdir()
        return json.loads((log / "launch.json").read_text())

    @staticmethod
    def budget(call):
        return call["argv"][call["argv"].index("--max-budget-usd") + 1]

    def test_the_run_is_the_family_and_the_prompt_says_so(self):
        _, (call,) = self.launch("--max-budget-usd", "60", "-p", "task")
        self.assertEqual(self.budget(call), "60")
        self.assertEqual(call["env"]["CLAUDE_FREEHAND_BUDGET"], "60")
        self.assertEqual(call["env"]["CLAUDE_FREEHAND_BUDGET_RUN_DIR"], call["env"]["CLAUDE_FREEHAND_RUN_DIR"])
        prompt = call["argv"][call["argv"].index("--system-prompt") + 1]
        self.assertIn("This run has a budget of $60 at API prices, shared with the runs started from its commands "
                      "and theirs", prompt)
        self.assertEqual(self.launch_json()["budget"], {"usd": 60.0, "left_at_start": 60.0,
                                                        "run_dir": call["env"]["CLAUDE_FREEHAND_RUN_DIR"]})

    def test_nothing_without_a_budget(self):
        _, (call,) = self.launch("-p", "task")
        self.assertNotIn("--max-budget-usd", call["argv"])
        self.assertNotIn("CLAUDE_FREEHAND_BUDGET", call["env"])
        self.assertNotIn("budget", call["argv"][call["argv"].index("--system-prompt") + 1])
        self.assertNotIn("budget", self.launch_json())

    def test_a_worker_gets_what_the_family_has_left(self):
        root = family_folder(self.tmp, 4.25)
        env = {"CLAUDE_FREEHAND_RUN_DIR": str(root), "CLAUDE_FREEHAND_BUDGET": "10",
               "CLAUDE_FREEHAND_BUDGET_RUN_DIR": str(root)}
        _, (call,) = self.launch("-p", "worker", env=env)
        self.assertEqual(self.budget(call), "5.75")
        self.assertEqual((call["env"]["CLAUDE_FREEHAND_BUDGET"], call["env"]["CLAUDE_FREEHAND_BUDGET_RUN_DIR"]),
                         ("10", str(root)))                   # its own workers count against the same budget
        prompt = call["argv"][call["argv"].index("--system-prompt") + 1]
        self.assertIn("This run has a budget of $10 at API prices", prompt)
        self.assertEqual(self.launch_json()["budget"]["left_at_start"], 5.75)

    def test_a_workers_own_smaller_budget_makes_it_a_family_of_its_own(self):
        root = family_folder(self.tmp, 4)
        env = {"CLAUDE_FREEHAND_RUN_DIR": str(root), "CLAUDE_FREEHAND_BUDGET": "10",
               "CLAUDE_FREEHAND_BUDGET_RUN_DIR": str(root)}
        _, (call,) = self.launch("-p", "worker", "--max-budget-usd", "2", env=env)
        self.assertEqual(self.budget(call), "2")
        self.assertEqual(call["env"]["CLAUDE_FREEHAND_BUDGET_RUN_DIR"], call["env"]["CLAUDE_FREEHAND_RUN_DIR"])
        _, (call,) = self.launch("-p", "worker", "--max-budget-usd", "8", env=env)    # more than is left: the family's
        self.assertEqual(self.budget(call), "6.0")

    def test_no_worker_starts_once_the_family_has_spent_it(self):
        root = family_folder(self.tmp, 10.5)
        proc, calls = self.launch("-p", "worker", code=2, env={
            "CLAUDE_FREEHAND_RUN_DIR": str(root), "CLAUDE_FREEHAND_BUDGET": "10",
            "CLAUDE_FREEHAND_BUDGET_RUN_DIR": str(root)})
        self.assertEqual(calls, [])
        self.assertIn("budget shared with the run that started this one is spent", proc.stderr)

    def test_a_handoff_gets_what_the_family_has_left_its_workers_included(self):
        _, calls = self.launch("--max-budget-usd", "5", "-p", "task", env={"STUB_HANDOFFS": "1",
                                                                          "STUB_WORKER_USD": "1.5"})
        self.assertEqual([self.budget(c) for c in calls], ["5", "3.5"])

    def test_not_a_number(self):
        proc, calls = self.launch("--max-budget-usd", "lots", "-p", "task", code=2)
        self.assertIn("--max-budget-usd takes dollars", proc.stderr)


class Meter(Sandbox):
    def line(self, run_dir, **env):
        start = (datetime.now(timezone.utc) - timedelta(seconds=30)).isoformat()
        t = self.tmp / "sess-1.jsonl"
        t.write_text("\n".join([
            json.dumps({"type": "user", "timestamp": start, "message": {"content": "task"}}),
            json.dumps({"type": "assistant", "timestamp": start, "message": {
                "id": "m1", "model": "claude-opus-5-5", "content": [{"type": "tool_use", "id": "c1"}],
                "usage": {"input_tokens": 0, "output_tokens": 50000}}})]) + "\n")       # $1 of output
        for marker in Path(run_dir).glob(".turn-*"):
            marker.unlink()
        event = json.dumps({"transcript_path": str(t), "tool_use_id": "c1"})
        out = subprocess.run(["python3", str(METER)], input=event, capture_output=True, text=True, cwd=self.tmp,
                             env={**self.env, "CLAUDE_FREEHAND_RUN_DIR": str(run_dir), **env})
        return json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_what_is_left_of_the_familys_budget_beside_the_cost(self):
        run = self.tmp / "run"
        run.mkdir()
        worker = family_folder(self.tmp, 17.8)                   # a worker's spending counts too
        family.append(run / "children.jsonl", {"run_dir": str(worker), "session": "w", "log": None, "pid": 1,
                                               "pgid": 1, "start": "x"})
        line = self.line(run, CLAUDE_FREEHAND_BUDGET="60", CLAUDE_FREEHAND_BUDGET_RUN_DIR=str(run))
        self.assertIn(" · $1.00 · $41.20 of $60 left · ", line)

    def test_over_it(self):
        run = self.tmp / "run"
        run.mkdir()
        line = self.line(run, CLAUDE_FREEHAND_BUDGET="0.5", CLAUDE_FREEHAND_BUDGET_RUN_DIR=str(run))
        self.assertIn(" · $1.00 · $0.50 over the $0.50 budget · ", line)

    def test_a_worker_counts_the_whole_family(self):
        run, root = self.tmp / "run", family_folder(self.tmp, 3)
        run.mkdir()
        family.append(root / "children.jsonl", {"run_dir": str(run), "session": "me", "log": None, "pid": 1,
                                                "pgid": 1, "start": "x"})
        line = self.line(run, CLAUDE_FREEHAND_BUDGET="7.5", CLAUDE_FREEHAND_BUDGET_RUN_DIR=str(root))
        self.assertIn(" · $1.00 · $3.50 of $7.50 left · ", line)

    def test_nothing_without_a_budget(self):
        run = self.tmp / "run"
        run.mkdir()
        self.assertNotIn("left", self.line(run))


class Summary(Sandbox):
    def summary(self, budget, worker_usd):
        log, run = self.tmp / "log", self.tmp / "run"
        log.mkdir()
        run.mkdir()
        worker_log = self.tmp / "worker-log"
        worker_log.mkdir()
        (worker_log / "summary.json").write_text(json.dumps({"cost_usd": worker_usd}))
        worker = self.tmp / "worker-run"
        worker.mkdir()
        (worker / "ended").touch()
        family.append(run / "children.jsonl", {"run_dir": str(worker), "session": "w", "log": str(worker_log),
                                               "pid": 1, "pgid": 1, "start": "x"})
        (log / "launch.json").write_text(json.dumps({"session_id": "s1", "run_dir": str(run),
                                                     "budget": {**budget, "run_dir": str(run)}}))
        subprocess.run([sys.executable, str(ROOT / "share" / "summary.py"), str(log), "0"], env=self.env,
                       capture_output=True, check=True)
        return json.loads((log / "summary.json").read_text())

    def test_records_the_budget_and_whether_the_family_stayed_within_it(self):
        data = self.summary({"usd": 5.0, "left_at_start": 5.0}, 4.5)
        self.assertEqual(data["cost_usd"], 4.5)
        self.assertEqual({k: v for k, v in data["budget"].items() if k != "run_dir"},
                         {"usd": 5.0, "left_at_start": 5.0, "family_cost_usd": 4.5, "within": True})

    def test_over_it(self):
        self.assertFalse(self.summary({"usd": 5.0, "left_at_start": 5.0}, 6)["budget"]["within"])


class Budget(Sandbox):
    def resolve(self, mine, **env):
        saved = {k: os.environ.pop(k) for k in ("CLAUDE_FREEHAND_BUDGET", "CLAUDE_FREEHAND_BUDGET_RUN_DIR")
                 if k in os.environ}
        os.environ.update(env)
        try:
            return family.budget(mine)
        finally:
            for k in env:
                os.environ.pop(k, None)
            os.environ.update(saved)

    def test_own_inherited_or_the_smaller(self):
        root = family_folder(self.tmp, 2)
        family_env = {"CLAUDE_FREEHAND_BUDGET": "10", "CLAUDE_FREEHAND_BUDGET_RUN_DIR": str(root)}
        self.assertIsNone(self.resolve(""))
        self.assertEqual(self.resolve("3"), "3\t-\t3")
        self.assertEqual(self.resolve("", **family_env), f"10\t{root}\t8.0")
        self.assertEqual(self.resolve("3", **family_env), "3\t-\t3")
        self.assertEqual(self.resolve("9", **family_env), f"10\t{root}\t8.0")
        family_folder(self.tmp, 12)
        self.assertEqual(self.resolve("", **family_env), f"10\t{root}\t0")
