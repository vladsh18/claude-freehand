"""What a run tells the person: the check run on finished work (--done), the problems a run reports (--report), the
commands the permission check refused; and the effort a worker inherits, and the eval switch that leaves out parts of
the prompt."""
import json
import subprocess
import sys

from support import ROOT, Sandbox

# A claude that records each call; given --resume, it writes the file the check looks for when STUB_FIX says so.
RECORDING = r'''#!/usr/bin/env python3
import json, os, sys
with open(os.environ["STUB_LOG"] + "l", "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
if "--resume" in sys.argv and os.environ.get("STUB_FIX"):
    n = sum(1 for a in open(os.environ["STUB_LOG"] + "l") if "--resume" in json.loads(a))
    if n >= int(os.environ["STUB_FIX"]):
        open("ok.txt", "w").write("ok")
'''


def runs(home):
    return home / ".local" / "state" / "claude-freehand" / "runs"


class Done(Sandbox):
    def launch(self, *args, env=None):
        self.write_exe("claude", RECORDING)
        self.link("claude-freehand")
        (self.tmp / "claude-call.jsonl").unlink(missing_ok=True)
        proc = subprocess.run([str(self.bin / "claude-freehand"), *args], env={**self.env, **(env or {})},
                              cwd=self.tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        calls = [json.loads(x) for x in (self.tmp / "claude-call.jsonl").read_text().splitlines()] \
            if (self.tmp / "claude-call.jsonl").exists() else []
        return proc, calls

    def summary(self):
        (log,) = runs(self.home).iterdir()
        return json.loads((log / "summary.json").read_text())

    def test_the_task_says_what_runs_when_it_ends(self):
        _, calls = self.launch("-p", "make ok.txt", "--done", "test -f ok.txt", env={"STUB_FIX": "1"})
        task = calls[0][calls[0].index("-p") + 1]
        self.assertTrue(task.startswith("make ok.txt\n\nWhen this task ends, the framework runs `test -f ok.txt` in "))
        self.assertIn("at most 3 times", task)
        self.assertIn("this session is paused, and the workers and jobs it left go on", task)
        self.assertIn("you can also run it yourself, at any time", task)
        self.assertNotIn("test -f ok.txt", calls[0][calls[0].index("--system-prompt") + 1])   # forks keep the cache

    def test_a_failed_check_goes_back_to_the_same_session_until_it_passes(self):
        proc, calls = self.launch("-p", "make ok.txt", "--done", "test -f ok.txt && echo fine || "
                                  "{ echo 'ok.txt is missing'; exit 4; }", env={"STUB_FIX": "2"})
        self.assertEqual((proc.returncode, len(calls)), (0, 3), proc.stderr)
        session = calls[0][calls[0].index("--session-id") + 1]
        for n, call in enumerate(calls[1:], start=1):
            self.assertEqual(call[call.index("--resume") + 1], session)
            self.assertEqual(call[-2], "--")
            # whole seconds of the shell's clock: a check under a second can still span a tick
            self.assertRegex(call[-1], rf"exited 4 after 0m [01]s \(time {n} of 3 it comes back\)")
            self.assertIn("ok.txt is missing", call[-1])
            self.assertIn("-p", call)
        self.assertEqual(self.summary()["done"]["exits"], [4, 4, 0])
        self.assertEqual(self.summary()["done"]["minutes"], [0.0, 0.0, 0.0])
        self.assertTrue(self.summary()["done"]["passed"])

    def test_at_most_the_tries_given(self):
        proc, calls = self.launch("-p", "x", "--done", "false", "--done-tries", "1")
        self.assertEqual(len(calls), 2)
        self.assertIn("`false` still exits 1 after 1 times back", proc.stderr)
        self.assertEqual(self.summary()["done"], {"command": "false", "passed": False, "exits": [1, 1],
                                                  "minutes": [0.0, 0.0]})
        self.assertIn("`false` still failed", proc.stderr)

    def test_only_with_a_task_given_with_p(self):
        self.link("claude-freehand")
        proc = subprocess.run([str(self.bin / "claude-freehand"), "--done", "true"], env=self.env, cwd=self.tmp,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("give the task with -p", proc.stderr)

    def test_no_check_without_done(self):
        _, calls = self.launch("-p", "x")
        self.assertEqual(len(calls), 1)
        self.assertNotIn("done", self.summary())


class Kept(Done):
    """Each run of the check is recorded with the lines that went, or would have gone, back to the session, and whether
    they did; a run stopped during the check still records it, and resuming the session later tells it."""

    def records(self):
        (log,) = [d for d in runs(self.home).iterdir() if (d / "done.jsonl").exists()]
        return [json.loads(x) for x in (log / "done.jsonl").read_text().splitlines()]

    def test_the_output_and_whether_it_went_back(self):
        self.launch("-p", "x", "--done", "test -f ok.txt || { echo 'ok.txt is missing'; exit 4; }",
                    env={"STUB_FIX": "1"})
        failed, passed = self.records()
        self.assertEqual((failed["exit"], failed["output"], failed["delivered"]), (4, "ok.txt is missing", True))
        self.assertEqual((passed["exit"], passed["output"]), (0, ""))
        self.assertNotIn("delivered", passed)

    def test_the_last_failure_after_the_last_try_never_went_back(self):
        self.launch("-p", "x", "--done", "seq 100; exit 2", "--done-tries", "1")
        first, last = self.records()
        self.assertEqual((first["delivered"], last["delivered"]), (True, False))
        self.assertEqual(last["output"].splitlines(), [str(n) for n in range(41, 101)])      # the tail it sends

    def stopped_in_the_check(self):
        """A run whose check is still running when the launcher gets TERM: what the launcher did, and its session."""
        self.write_exe("claude", RECORDING)
        self.link("claude-freehand")
        check = "kill -TERM $CLAUDE_FREEHAND_LAUNCHER_PID; sleep 1; echo 'the fixture is broken'; exit 3"
        proc = subprocess.run([str(self.bin / "claude-freehand"), "-p", "x", "--done", check], env=self.env,
                              cwd=self.tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        calls = [json.loads(x) for x in (self.tmp / "claude-call.jsonl").read_text().splitlines()]
        return proc, calls, check

    def test_a_signal_during_the_check_still_records_it(self):
        proc, calls, check = self.stopped_in_the_check()
        self.assertEqual((proc.returncode, len(calls)), (143, 1), proc.stderr)
        (record,) = self.records()
        self.assertEqual((record["command"], record["exit"], record["output"], record["delivered"]),
                         (check, 3, "the fixture is broken", False))
        self.assertEqual(self.summary()["done"]["exits"], [3])

    def test_resuming_the_session_tells_it_once(self):
        _, calls, check = self.stopped_in_the_check()
        session = calls[0][calls[0].index("--session-id") + 1]
        _, calls = self.launch("--resume", session, "-p", "go on")
        task = calls[0][calls[0].index("-p") + 1]
        self.assertTrue(task.startswith("go on\n\nAfter this session last ended, the framework ran "
                                        f"`{check}` in {self.tmp.resolve()}: it exited 3 after 0m "), task)
        self.assertIn("s. That result has not been in this conversation before. The last lines", task)
        self.assertTrue(task.endswith("The last lines of its output:\n\n```\nthe fixture is broken\n```"), task)
        _, calls = self.launch("--resume", session, "-p", "go on")       # the run that told it is now the last
        self.assertEqual(calls[0][calls[0].index("-p") + 1], "go on")

    def test_not_when_it_heard_or_passed(self):
        _, calls = self.launch("-p", "x", "--done", "test -f ok.txt || exit 4", env={"STUB_FIX": "1"})
        session = calls[0][calls[0].index("--session-id") + 1]
        _, calls = self.launch("--resume", session, "-p", "go on")
        self.assertEqual(calls[0][calls[0].index("-p") + 1], "go on")


class Repeated(Done):
    """A failure after another in the same run says how many of its lines the previous one's had too."""

    def test_counted_in_the_message_and_the_record(self):
        check = ("n=$(cat n 2>/dev/null || echo 0); echo $((n + 1)) > n; "
                 "if [ $n = 0 ]; then printf 'a\\nb\\n  c  \\n\\n'; else printf 'a\\n\\nc\\nd\\na\\n'; fi; exit 1")
        _, calls = self.launch("-p", "x", "--done", check, "--done-tries", "2")
        first, second = calls[1][-1], calls[2][-1]
        self.assertNotIn("previous failure", first)
        self.assertTrue(second.endswith("```\n\n3 of these lines were also in the previous failure."), second)
        (log,) = runs(self.home).iterdir()
        records = [json.loads(x) for x in (log / "done.jsonl").read_text().splitlines()]
        self.assertEqual([r.get("repeated") for r in records], [None, 3, 4])

    def test_lines_match_once_stripped_and_empty_ones_do_not_count(self):
        sys.path.insert(0, str(ROOT / "share"))
        import done
        self.assertEqual(done.repeated(["  x", "", "y", "z "], ["x ", "", "z"]), 2)
        self.assertEqual(done.repeated(["", " "], ["", " "]), 0)


class Report(Sandbox):
    def test_a_problem_reaches_the_summary_and_the_person(self):
        self.link("claude-freehand")
        stub = RECORDING + r'''
import subprocess
subprocess.run([os.environ["CLAUDE_FREEHAND_BIN"], "--report", "the", "fixtures", "are", "missing"], check=True)
'''
        self.write_exe("claude", stub)
        proc = subprocess.run([str(self.bin / "claude-freehand"), "-p", "x"], env=self.env, cwd=self.tmp,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        (log,) = runs(self.home).iterdir()
        data = json.loads((log / "summary.json").read_text())
        self.assertEqual([p["problem"] for p in data["problems"]], ["the fixtures are missing"])
        self.assertIn("1 problem(s) reported", proc.stderr)

    def test_the_prompt_says_how_in_headless_runs(self):
        self.link("claude-freehand")
        subprocess.run([str(self.bin / "claude-freehand"), "-p", "x"], env=self.env, cwd=self.tmp,
                       capture_output=True, stdin=subprocess.DEVNULL)
        prompt = self.call()["argv"][self.call()["argv"].index("--system-prompt") + 1]
        self.assertIn('claude-freehand --report "<text>"` records a problem for the person', prompt)

    def test_only_from_a_runs_commands(self):
        self.link("claude-freehand")
        proc = subprocess.run([str(self.bin / "claude-freehand"), "--report", "x"], env=self.env,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


class Refused(Sandbox):
    def test_the_summary_counts_what_the_permission_check_refused(self):
        sys.path.insert(0, str(ROOT / "share"))
        import summary
        rec = {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "content": [{"type": "text", "text": "Permission for this action was denied. "
                                                 "Reason: [PII Data Handling] reading another run. Ask."}]},
            {"type": "tool_result", "content": "fine"}]}}
        self.assertEqual(summary.refusals(rec), ["[PII Data Handling] reading another run"])
        self.assertEqual(summary.refusals({"type": "assistant", "message": {}}), [])


class Effort(Sandbox):
    def launch(self, *args, env=None):
        self.link("claude-freehand")
        proc = subprocess.run([str(self.bin / "claude-freehand"), *args], env={**self.env, **(env or {})},
                              cwd=self.tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        call = self.call()
        return call["argv"], call["env"]

    def test_a_worker_runs_its_runs_effort_unless_given_one(self):
        parent = self.tmp / "parent-run"
        parent.mkdir()
        argv, env = self.launch("-p", "x", "--effort", "max")
        self.assertEqual((argv[argv.index("--effort") + 1], env["CLAUDE_FREEHAND_EFFORT"]), ("max", "max"))
        worker = {"CLAUDE_FREEHAND_RUN_DIR": str(parent), "CLAUDE_FREEHAND_EFFORT": "max"}
        argv, _ = self.launch("-p", "w", env=worker)
        self.assertEqual(argv[argv.index("--effort") + 1], "max")
        argv, _ = self.launch("-p", "w", "--effort=low", env=worker)
        self.assertEqual((argv[argv.index("--effort=low")], argv.count("--effort")), ("--effort=low", 0))

    def test_high_for_a_run_of_its_own(self):
        argv, env = self.launch("-p", "x", env={"CLAUDE_FREEHAND_EFFORT": "max"})
        self.assertEqual((argv[argv.index("--effort") + 1], env["CLAUDE_FREEHAND_EFFORT"]), ("high", "high"))


class Drop(Sandbox):
    def prompt(self, drop=None, ok=True):
        self.link("claude-freehand")
        env = {**self.env, **({"CLAUDE_FREEHAND_DROP": drop} if drop else {})}
        proc = subprocess.run([str(self.bin / "claude-freehand"), "-p", "x", "--max-minutes", "30"], env=env,
                              cwd=self.tmp, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if not ok:
            return proc
        self.assertEqual(proc.returncode, 0, proc.stderr)
        argv = self.call()["argv"]
        return argv[argv.index("--system-prompt") + 1]

    def test_leaves_out_the_parts_named_and_nothing_else(self):
        whole = self.prompt()
        lean = self.prompt("best-effort,commits,wait,report,handoff,recorded")
        self.assertIn("giving it your best effort", whole)
        for gone in ("giving it your best effort", "meter names each change since this run started", "--wait [seconds]",
                     "--report", "Your conversation is recorded in",
                     "To go on with a smaller one"):
            self.assertIn(gone, whole)
            self.assertNotIn(gone, lean)
        self.assertIn("as efficiently and accurately as possible.", lean)
        self.assertIn("This run has a deadline:", lean)
        self.assertIn("which is paid for. An output over", lean)
        self.assertIn("it is stopped when this run is stopped. Given `--resume", lean)

    def test_every_part_is_found_in_the_prompt(self):
        sys.path.insert(0, str(ROOT / "share"))
        import drop
        whole = self.prompt()
        for name in [*drop.PARAGRAPHS, *drop.PHRASES]:
            if name in ("progress", "interactive"):
                continue                       # interactive runs only
            self.assertNotEqual(drop.drop(whole, [name]), whole, name)

    def test_an_unknown_part_stops_the_launcher(self):
        proc = self.prompt("no-such-part", ok=False)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("no part named no-such-part", proc.stderr)


class TimeLeft(Done):
    """A headless run of its own that ends a session with more than two minutes and a tenth of its time left is
    resumed once with the time left; a worker is not, nor a run without a deadline, nor one near its end."""

    def test_resumed_once_with_the_time_left(self):
        proc, calls = self.launch("-p", "x", "--max-minutes", "30")
        self.assertEqual(len(calls), 2, proc.stderr)
        last = calls[1]
        self.assertEqual(last[last.index("--resume") + 1], calls[0][calls[0].index("--session-id") + 1])
        self.assertRegex(last[-1], r"^This session ended at \d\d:\d\d, (29|30) min before the run's deadline "
                                   r"\(.*\)\. The next reply without a tool call ends the run\.$")
        self.assertAlmostEqual(self.summary()["resumed_with_time_left_min"], 30, delta=1)
        prompt = calls[0][calls[0].index("--system-prompt") + 1]
        self.assertIn("When a headless run that no other run started ends a session with more than two minutes and a "
                      "tenth of its time left, the framework resumes that session once", prompt)

    def test_after_the_check_passes_and_the_check_runs_again_after(self):
        proc, calls = self.launch("-p", "x", "--max-minutes", "30", "--done", "true")
        self.assertEqual(len(calls), 2, proc.stderr)
        self.assertEqual(self.summary()["done"]["exits"], [0, 0])

    def test_not_without_a_deadline_near_it_or_in_a_worker_or_dropped(self):
        self.assertEqual(len(self.launch("-p", "x")[1]), 1)
        self.assertEqual(len(self.launch("-p", "x", "--max-minutes", "2")[1]), 1)
        self.assertEqual(len(self.launch("-p", "x", "--max-minutes", "30",
                                         env={"CLAUDE_FREEHAND_RUN_DIR": str(self.tmp)})[1]), 1)
        _, calls = self.launch("-p", "x", "--max-minutes", "30", env={"CLAUDE_FREEHAND_DROP": "time-left"})
        self.assertEqual(len(calls), 1)
        self.assertNotIn("resumes that session once", calls[0][calls[0].index("--system-prompt") + 1])
