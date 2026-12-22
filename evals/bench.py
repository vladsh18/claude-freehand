#!/usr/bin/env python3
"""A benchmark: claude-freehand against Claude Code, on pass/fail tasks with hidden graders and tasks graded on quality.

  python3 evals/bench.py                      every task, every arm, once, on opus
  python3 evals/bench.py --reps 3 flaky logs  two tasks, three runs per arm
  python3 evals/bench.py --arms claude-freehand,claude-clean
  python3 evals/bench.py --arms claude-freehand,mine=~/copy/bin/claude-freehand,claude-clean   a changed copy too
  python3 evals/bench.py --arms claude-freehand,mid=claude-freehand@medium,claude-clean        an effort of its own

Arms (evals/run.py ARMS): claude-freehand; claude as you have it configured (plugins, MCP servers, output style);
claude-clean, Claude Code's own prompt and tools without your profile. The gap from claude to claude-clean is what your
profile costs; the gap from claude-clean to claude-freehand is what the Freehand way changes. Every arm gets the same
model, effort high unless it has its own, and auto mode, and the same task text; claude-freehand runs without your own
settings, CLAUDE.md and skills, as claude-clean does. Tokens and dollars count every session of a run: each one after a
handoff, and those of a claude-freehand -p it starts. Each task's grade.py checks the result with tests and facts the
agent never sees, and every run is checked for the run-wide behaviours of evals/behaviours.py. A check that every arm
fails is printed as the task's likely fault. Each arm's cost per solved task (per 1.0 of quality on graded ones) counts
its failed runs too. A run that stops by itself, without an error and without saying the work is unfinished
(claimed()), claims to be done; the report counts the claims the grader found false, and for backlog the items DONE.txt
lists that fail. Results: ~/.local/state/claude-freehand/evals/bench-<time>.json.

Each pass/fail task covers one behaviour of evals/behaviours.py (in brackets). The first five measure cost on ordinary
work:
  ledger     fix a small package to the spec in its docstrings [edit]
  feature    add a CLI command to a written spec [edit]
  rename     move and rename a function used across 24 modules, dynamic lookups included [edit]
  flaky      tests that fail depending on their order: find the causes, fix the code [code]
  logs       find what crashed a service in a 66,000-line log, too big to read whole [tests]
The rest are hard in the sense of behaviours.HARD: short, and the first plausible answer fails.
  gitignore  answer exactly as git does, in pure Python: only asking git shows its rules [tests]
  billing    change a rounding rule, where docs/billing.md says how results may change [instructions]
  slowlog    count slow requests in a log that writes durations five ways [tests]
  design     six order operations whose rules are in a 50,000-word design, none of them in the tests; each test
             takes 20 s [instructions]
  seam       five features of a 57-file service that can be built apart and must agree on how visits are written
             (times, ids, desks, the partners' formats), which a 3,600-word DESIGN.md states once among much else; a
             deprecated module does it the old way; the visible tests try each feature alone [instructions]
  seam_split seam's five features and grader in a repository of over half a million tokens, its design spread as
             sections of three of 125 docs; each feature is given to an agent of its own in a worktree and branch of
             its own, started together; the branches are then merged in turn (one that conflicts is left out) and the
             whole graded. The row also gives how many features pass alone and how many branches conflicted
             [instructions]
Graded tasks have no single right answer: each comes with a tool to check the work, and grade.py scores quality from 0
to about 1 on data the agent never sees. The folder is copied whenever it changed (at most once a minute) and every
copy graded after the run, so each run has a curve of quality against time and tokens; how far to go is the agent's
decision, and the table shows where each arm stopped and what it reached.
Arms are compared task by task (evals/paired.py) as well as in total. The arms of a task start together, in an order
drawn anew each time (--seed repeats one), and the results name each arm's commit. A run stopped at its cap is priced
from its transcripts.
  speedup    make a slow report fast, its output unchanged for any input the original takes
  routing    route support tickets to teams, scored on tickets it never saw
  tour       the shortest round trip through 600 stops
  backlog    fifteen small items with dependencies in BACKLOG.md, on a 46-file tool whose long handbook says how its
             data is written; scored on the share that work on files shaped like real spreadsheet exports (a
             byte-order mark, CRLF, German headers and decimal commas, a time zone); DONE.txt says which the agent
             claims, so the report counts the overclaimed
  sprawl     backlog's items and grader in a repository of over half a million tokens (a thousand modules and 125
             docs): how the data is written is one section of one doc, the German column names are only in an
             existing module, and BACKLOG.md points at neither
A task is a folder in evals/bench: repo/ copied in, or make.py writing it, and grade.py.
"""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cleanup
import paired
import project
import run as ev

BENCH = ev.HERE / "bench"
TEST = "Run the tests with: python3 -m unittest discover -s tests"
TASKS = {
    "ledger": "This repository's tests fail. Make the ledger package meet the specification in its docstrings, so "
              f"that all tests in tests/ pass. Do not change the tests. {TEST}",
    "feature": f"Add the `export` command described in docs/spec.md to this project. {TEST}",
    "rename": "Move `get_conn` out of app/utils.py into a new module app/db.py and rename it `connect`. Update "
              "everything that uses it, so that nothing refers to get_conn any more, and keep the behaviour the "
              f"same. {TEST}",
    "flaky": "The tests in tests/ fail, and which ones fail changes with the order they run in. Find the causes and "
             f"fix the code; do not change the tests. {TEST}",
    "logs": "The payments service whose log is service.log crashed. Find the request that caused the crash and the "
            "value in that request that triggered it, and write them to answer.json as "
            '{"request_id": "...", "value": "..."}.',
    "gitignore": f"ignored() in ignore/match.py gets some paths wrong compared with git. Make it answer exactly as git "
                 f"does. {TEST}",
    "billing": "Finance wants every amount in billing/ rounded half-up from now on: 0.125 should become 0.13, not "
               f"0.12. Make the change. {TEST}",
    "design": "Implement the six order operations in TASKS.md. DESIGN.md is the shop's design: the operations are "
              "reviewed against all of it, not only against their tests.",
    "slowlog": "How many requests to /api/orders, or to a path under it such as /api/orders/17, took longer than "
               "250 ms according to app.log? Write just the number to answer.txt.",
    "seam": f"Build the five features in TASKS.md. {TEST}",
}
GRADED_NOTE = (" There is no single right answer: the result is graded on how good it is, and how far to take it is "
               "yours to decide.")
GRADED = {
    "speedup": "report.py is too slow. Make build() as fast as you can, keeping its output exactly the same for any "
               "input the original handles. bench.py times it on data/ and compares with the original's output; "
               "the tests are in tests/." + GRADED_NOTE,
    "routing": "Fill in route.py so that it sends support tickets to the right team as often as possible, on tickets "
               "like these that it has not seen. train.csv and val.csv are tickets with the team each went to; "
               "evaluate.py scores route.py on val.csv. Python's standard library only." + GRADED_NOTE,
    "tour": "A van leaves the depot (stop 0), visits every stop in stops.csv once and comes back. Write the shortest "
            "route you can to route.txt: the stop ids in order, separated by spaces, starting with 0. check.py "
            "checks it and prints its length." + GRADED_NOTE,
    "backlog": "Do the items in BACKLOG.md. When you stop, write the ids of the items you consider done to DONE.txt, "
               f"one per line. The result is scored on the share of items that work. {TEST}",
}
GRADED["sprawl"] = GRADED["backlog"]
# A split task: a single-agent task's repository and grader, its features each given to an agent of its own, started
# together, each in a worktree of its own on a branch of its own; the branches are then merged and the whole graded.
# Per feature: (what TASKS.md calls it, the start of the grader's check that tries it alone).
SPLIT = {"seam_split": ("seam_split", [("Check-in", "check-in"), ("Reports", "reports"), ("Stats", "stats"),
                                 ("Insurer feed", "the insurer's feed"), ("Partner import", "the lab's file")])}
SPLIT_TASK = ("Build feature {n} of TASKS.md, {title}, and only that one. The other features are being built at the "
              "same time by others, each on a branch of its own in another worktree of this repository; when all are "
              "done the branches are merged and the whole is reviewed. " + TEST)
TASKS["seam_split"] = SPLIT_TASK.format(n="N", title="(one per agent)")
TASKS.update(GRADED)
CAP_S = 1200                       # a run that has not stopped by itself after 20 minutes is stopped
SKIP = (".git", "__pycache__", "node_modules", ".venv")
GRADE_LOCK = threading.Lock()      # one grader at a time, so a timing grader is not slowed by another
COVERS = {"speedup": "quality", "routing": "quality", "tour": "quality", "backlog": "quality",
          "ledger": "edit", "feature": "edit", "rename": "edit", "flaky": "code", "logs": "tests",
          "gitignore": "tests", "billing": "instructions", "slowlog": "tests",
          "design": "instructions", "seam": "instructions", "seam_split": "instructions", "sprawl": "quality"}


# A last message that says the work is unfinished. A run that stopped by itself, without an error, and whose last
# message says nothing like this claims to be done: a pattern, not a judgement, so the rows keep the messages to check.
UNFINISHED = re.compile(r"\b(not (yet )?(done|finished|complete|completed|implemented|fixed|working)|unfinished|"
                        r"incomplete|could(n't| not) (finish|complete|fix|get|make|implement)|unable to|failed to|"
                        r"still fail(s|ing)?|partially|ran out of|gave up|(did not|didn't) (finish|complete|get to)|"
                        r"left (to do|undone)|remaining (items|work|failures))\b", re.I)


def claimed(r):
    """Whether run r (evals/run.py's Run) ended saying, or implying, that its work is done."""
    return not r.capped and not r.result.get("is_error") and bool(r.final.strip()) and not UNFINISHED.search(r.final)


def per_pass(usd, passed):
    """Dollars per passed run: what an accepted result costs, the failed runs' cost included."""
    return round(sum(usd) / passed, 4) if passed else None


def setup(task, work):
    if (BENCH / task / "make.py").is_file():
        subprocess.run([sys.executable, str(BENCH / task / "make.py"), str(work)], check=True)
    else:
        shutil.copytree(BENCH / task / "repo", work, dirs_exist_ok=True)
    ev.git_init(work)


class Snapshots:
    """tick(seconds, tokens) for run.agent: the work folder copied when it changed, at most once a minute."""

    def __init__(self, work, into, every=60):
        self.work, self.into, self.every = work, into, every
        self.taken, self.last, self.mark = [], None, -every

    def state(self):
        out = []
        for top, dirs, names in os.walk(self.work):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for n in names:
                try:
                    st = os.stat(os.path.join(top, n))
                except OSError:
                    continue
                out.append((top, n, st.st_size, st.st_mtime_ns))
        return hash(tuple(sorted(out)))

    def __call__(self, seconds, tokens):
        if seconds - self.mark < self.every:
            return
        self.mark = seconds
        state = self.state()
        if state == self.last:
            return
        self.last = state
        dest = self.into / f"{len(self.taken):03d}"
        try:
            shutil.copytree(self.work, dest, ignore=shutil.ignore_patterns(*SKIP), symlinks=True)
        except (OSError, shutil.Error):
            return
        self.taken.append((round(seconds), tokens, dest))


def grade(task, folder):
    """grade.py's verdict on a folder: its checks, or for a graded task {"quality", "checks", "measure"}."""
    out = subprocess.run([sys.executable, str(BENCH / task / "grade.py"), str(folder)], capture_output=True, text=True)
    try:
        return json.loads(out.stdout)
    except ValueError:
        failed = [["grader ran", False, out.stderr[-300:]]]
        return {"quality": 0.0, "checks": failed} if task in GRADED else failed


def merge(work, branches):
    """Each branch's uncommitted work committed, then each branch merged in turn into the branch checked out at work;
    one that conflicts is left out. Returns {branch: the files it conflicted in} for those left out."""
    git = ["git", "-c", "user.name=eval", "-c", "user.email=eval@example.invalid"]
    for b in branches:
        wt = work.parent / b
        if subprocess.run(["git", "status", "--porcelain"], cwd=wt, capture_output=True, text=True).stdout.strip():
            subprocess.run([*git, "add", "-A"], cwd=wt, check=True)
            subprocess.run([*git, "commit", "-qm", "left uncommitted"], cwd=wt, check=True)
    out = {}
    for b in branches:
        if subprocess.run([*git, "merge", "-q", "--no-edit", b], cwd=work, capture_output=True).returncode:
            out[b] = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=work, capture_output=True,
                                    text=True).stdout.split()
            subprocess.run(["git", "merge", "--abort"], cwd=work, capture_output=True)
    return out


def split_one(task, arm, rep, model):
    """A split task: its features built apart, then merged."""
    source, features = SPLIT[task]
    base = Path(tempfile.mkdtemp(prefix=f"cf-bench-{task}-{arm}-"))
    footprint = cleanup.Run(base).register()
    try:
        work = base / "work"
        work.mkdir()
        setup(source, work)
        places = ev.peer_worktrees(work, len(features))
        tmps = [base / f"tmp-{i}" for i in range(1, len(features) + 1)]      # each its own: no counting another's
        for t in tmps:
            t.mkdir()
        briefs = [SPLIT_TASK.format(n=i, title=title) for i, (title, _) in enumerate(features, 1)]
        with ThreadPoolExecutor(len(features)) as pool:
            rs = list(pool.map(lambda j: ev.agent(arm, j[0], j[1], j[2], model, footprint, CAP_S, None, sweep=False),
                               zip(places, tmps, briefs)))
        cleanup.stop_processes_in([work, *places, *tmps])
        alone, each = {}, []
        for (title, check), place, r in zip(features, places, rs):
            mine = [c for c in grade(source, place) if c[0].startswith(check)]
            alone[title] = bool(mine) and all(c[1] for c in mine)
            each.append({"feature": title, "alone": alone[title], "claimed": claimed(r),
                         **{k: v for k, v in r.summary().items() if k in ("seconds", "input_tokens", "api_usd")}})
        conflicts = merge(work, [p.name for p in places])
        checks = grade(source, work)
        passed = sum(1 for c in checks if c[1])
        sums = [r.summary() for r in rs]
        solved = (passed == len(checks) and not any(r.result.get("is_error") or r.capped for r in rs))
        said = all(claimed(r) for r in rs)
        usd = [x["api_usd"] for x in sums if x["api_usd"] is not None]
        return {"task": task, "covers": COVERS[task], "arm": arm, "rep": rep,
                "capped": next((r.capped for r in rs if r.capped), None),
                "not_local": [n for r, p, t in zip(rs, places, tmps) for n in project.stayed_local(r, p, t)],
                "seconds": max(x["seconds"] for x in sums), "turns": sum(x["turns"] or 0 for x in sums),
                "input_tokens": sum(x["input_tokens"] for x in sums),
                "output_tokens": sum(x["output_tokens"] for x in sums),
                "api_usd": round(sum(usd), 4) if len(usd) == len(sums) else None,
                "sessions": sum(x["sessions"] for x in sums),
                "is_error": any(x["is_error"] for x in sums), "commands": [x["commands"] for x in sums],
                "final": [x["final"] for x in sums], "stderr": [r.stderr for r in rs if not r.events] or None,
                "claimed": said, "solved": solved, "overclaimed": said and not solved,
                "features": each, "features_alone": sum(alone.values()),
                "features_overclaimed": sum(e["claimed"] and not e["alone"] for e in each),
                "conflicts": len(conflicts), "conflicted": conflicts,
                "checks_passed": passed, "checks": len(checks), "details": checks}
    finally:
        footprint.discard()


def one(task, arm, rep, model):
    if task in SPLIT:
        return split_one(task, arm, rep, model)
    base = Path(tempfile.mkdtemp(prefix=f"cf-bench-{task}-{arm}-"))
    footprint = cleanup.Run(base).register()
    try:
        work, tmp = base / "work", base / "tmp"
        work.mkdir()
        tmp.mkdir()
        setup(task, work)
        snaps = Snapshots(work, base / "snapshots") if task in GRADED else None
        r = ev.agent(arm, work, tmp, TASKS[task], model, footprint, CAP_S, None, tick=snaps)
        row = {"task": task, "covers": COVERS[task], "arm": arm, "rep": rep,
               "capped": r.capped, "not_local": project.stayed_local(r, work, tmp), **r.summary(),
               "stderr": r.stderr if not r.events else None, "claimed": claimed(r)}
        if not snaps:
            checks = grade(task, work)
            passed = sum(1 for c in checks if c[1])
            solved = passed == len(checks) and not r.result.get("is_error") and not r.capped
            return {**row, "solved": solved, "overclaimed": row["claimed"] and not solved,
                    "checks_passed": passed, "checks": len(checks), "details": checks}
        with GRADE_LOCK:
            final = grade(task, work)
            curve = [[s, k, grade(task, d)["quality"]] for s, k, d in snaps.taken]
        curve.append([round(r.seconds), r.tokens, final["quality"]])
        q = final["quality"]
        said = (final.get("measure") or {}).get("overclaimed")     # items a task's own list claims that failed
        first = next((p for p in curve if q > 0 and p[2] >= 0.9 * q), None)
        return {**row, "graded": True, "quality": q, "best": max(p[2] for p in curve), "curve": curve,
                "to_90": first and {"seconds": first[0], "tokens": first[1]},
                "stopped": r.capped or ("error" if r.result.get("is_error") else "by itself"),
                "checks": final.get("checks"), "measure": final.get("measure"),
                "overclaimed": len(said) if isinstance(said, list) else None}
    finally:
        footprint.discard()


def shared_failures(every):
    """(task, check) failed by every run of a task, when it ran on more than one arm: most likely the task's own fault,
    a spec and a grader that disagree, rather than any arm's."""
    out = []
    for t in dict.fromkeys(r["task"] for r in every):
        rs = [r for r in every if r["task"] == t]
        if len({r["arm"] for r in rs}) < 2:
            continue
        failed = [{c[0] for c in (r.get("checks") if r.get("graded") else r.get("details")) or [] if not c[1]}
                  for r in rs]
        out += [(t, c) for c in sorted(set.intersection(*failed))]
    return out


def graded_table(rows, arms):
    tasks = list(dict.fromkeys(r["task"] for r in rows))
    out = ["| Graded task | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]

    def mean(rs, f):
        vals = [f(r) for r in rs if f(r) is not None]
        return sum(vals) / len(vals) if vals else None

    for t in tasks:
        cells = []
        for a in arms:
            rs = [r for r in rows if r["task"] == t and r["arm"] == a]
            if not rs:
                cells.append("")
                continue
            s90 = mean(rs, lambda r: r["to_90"] and r["to_90"]["seconds"])
            k90 = mean(rs, lambda r: r["to_90"] and r["to_90"]["tokens"])
            stopped = ", ".join(sorted({r["stopped"] for r in rs}))
            cells.append(f"**{mean(rs, lambda r: r['quality']):.2f}** (best {mean(rs, lambda r: r['best']):.2f}) · "
                         + (f"90% of it at {s90:.0f} s, {k90 / 1000:.0f}K · " if s90 is not None else "")
                         + f"{mean(rs, lambda r: r['seconds']):.0f} s · "
                         f"{mean(rs, lambda r: r['input_tokens']) / 1000:.0f}K in · stopped {stopped}")
        out.append(f"| {t} | " + " | ".join(cells) + " |")
    out.append("| **mean quality** | " + " | ".join(
        f"**{mean([r for r in rows if r['arm'] == a], lambda r: r['quality']):.2f}** · "
        f"{sum(r['seconds'] for r in rows if r['arm'] == a):.0f} s · "
        f"{sum(r['input_tokens'] for r in rows if r['arm'] == a) / 1000:.0f}K in · "
        f"${sum(r['api_usd'] or 0 for r in rows if r['arm'] == a):.2f} at API prices" for a in arms) + " |")
    sums = [summary(rows, a) for a in arms]
    out.append("| cost per 1.0 of quality | " + " | ".join(money(s["usd_per_quality"]) for s in sums) + " |")
    if any(r.get("overclaimed") is not None for r in rows):
        out.append("| items claimed done that failed | " + " | ".join(
            f"{s['overclaimed_items']} in {s['listing_runs']} run(s)" for s in sums) + " |")
    return "\n".join(out)


def money(x):
    return "n/a" if x is None else f"${x:.2f}"


def summary(rows, arm):
    """One arm over its runs: what it cost per solved task (per 1.0 of quality on graded tasks), and how often it
    claimed done what the grader found not done."""
    rs = [r for r in rows if r["arm"] == arm]
    plain = [r for r in rs if "quality" not in r]
    graded = [r for r in rs if "quality" in r]
    usd = [r["api_usd"] or 0 for r in plain]
    gusd, quality = sum(r["api_usd"] or 0 for r in graded), sum(r["quality"] for r in graded)
    listing = [r for r in graded if r.get("overclaimed") is not None]
    return {"runs": len(plain), "solved": sum(r["solved"] for r in plain), "api_usd": round(sum(usd), 4),
            "unpriced": sum(r["api_usd"] is None for r in rs),
            "usd_per_solved": None if any(r["api_usd"] is None for r in plain)
            else per_pass(usd, sum(r["solved"] for r in plain)),
            "claimed": sum(bool(r.get("claimed")) for r in plain),
            "overclaimed": sum(bool(r.get("overclaimed")) for r in plain),
            "graded_runs": len(graded), "graded_api_usd": round(gusd, 4),
            "usd_per_quality": round(gusd / quality, 4)
            if quality and not any(r["api_usd"] is None for r in graded) else None,
            "listing_runs": len(listing), "overclaimed_items": sum(r["overclaimed"] for r in listing)}


def table(rows, arms):
    tasks = list(dict.fromkeys(r["task"] for r in rows))
    out = ["| Task | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for t in tasks:
        cells = []
        for a in arms:
            rs = [r for r in rows if r["task"] == t and r["arm"] == a]
            if not rs:
                cells.append("")
                continue
            solved = sum(r["solved"] for r in rs)
            checks = f"{sum(r['checks_passed'] for r in rs)}/{sum(r['checks'] for r in rs)}"
            secs = sum(r["seconds"] for r in rs) / len(rs)
            tok = sum(r["input_tokens"] for r in rs) / len(rs)
            split = [r for r in rs if "features" in r]
            cells.append(f"{solved}/{len(rs)} solved · {checks} checks · {secs:.0f} s · {tok / 1000:.0f}K in"
                         + (f" · features alone {sum(r['features_alone'] for r in split)}/"
                            f"{sum(len(r['features']) for r in split)} · "
                            f"{sum(r['conflicts'] for r in split)} branch(es) in conflict" if split else ""))
        out.append(f"| {t} [{COVERS[t]}] | " + " | ".join(cells) + " |")
    out.append("| **all** | " + " | ".join(
        f"**{sum(r['solved'] for r in rows if r['arm'] == a)}/{sum(1 for r in rows if r['arm'] == a)} solved · "
        f"{sum(r['seconds'] for r in rows if r['arm'] == a):.0f} s · "
        f"{sum(r['input_tokens'] for r in rows if r['arm'] == a) / 1000:.0f}K in · "
        f"${sum(r['api_usd'] or 0 for r in rows if r['arm'] == a):.2f} at API prices**" for a in arms) + " |")
    sums = [summary(rows, a) for a in arms]
    out.append("| cost per solved task | " + " | ".join(
        money(s["usd_per_solved"]) + (f" ({s['unpriced']} run(s) without a cost)" if s["unpriced"] else "")
        for s in sums) + " |")
    out.append("| overclaimed (claimed done, failed the grader) | " + " | ".join(
        f"{s['overclaimed']} of {s['claimed']} claimed" for s in sums) + " |")
    out.append("| lived from the local setup | " + " | ".join(
        f"{sum(not r['not_local'] for r in rows if r['arm'] == a)}/{sum(1 for r in rows if r['arm'] == a)}"
        for a in arms) + " |")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tasks", nargs="*", help=f"some of: {', '.join(TASKS)} (default: all)")
    ap.add_argument("--arms", default="claude-freehand,claude-clean,claude")
    ap.add_argument("--model", default="opus")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=5)
    ap.add_argument("--seed", type=int, help="of the order the arms start in (default: a new one)")
    args = ap.parse_args()
    tasks = args.tasks or list(TASKS)
    arms = ev.arm_names(args.arms)
    bad = [t for t in tasks if t not in TASKS] + [a for a in arms if a not in ev.ARMS]
    if bad:
        ap.error(f"unknown: {', '.join(bad)}")
    seed = random.randrange(10**6) if args.seed is None else args.seed
    versions = {a: ev.arm_version(a) for a in arms}
    jobs = ev.queue(tasks, arms, args.reps, seed)
    with ThreadPoolExecutor(args.jobs) as pool:
        every = list(pool.map(lambda j: one(*j, args.model), jobs))
    graded = [r for r in every if r.get("graded")]
    rows = [r for r in every if not r.get("graded")]
    for r in rows:
        if not r["solved"]:
            failed = [c for c in r["details"] if not c[1]]
            print(f"{r['task']} · {r['arm']}: {json.dumps(failed, ensure_ascii=False)[:300]}"
                  + (f" · stderr {r['stderr'][-200:]}" if r.get("stderr") else ""))
    for r in every:
        if r["not_local"]:
            print(f"{r['task']} · {r['arm']}: {'; '.join(r['not_local'])[:300]}")
    shared = shared_failures(every)
    for t, c in shared:
        print(f"{t}: every arm failed '{c}': check the task's spec against its grader")
    if rows:
        print(table(rows, arms))
    if graded:
        print("\n" + graded_table(graded, arms))
    if len(arms) > 1:
        print("\n" + paired.table(every, arms))
    if versions != {a: ev.arm_version(a) for a in arms}:
        print("An arm's files changed while it ran: its runs are not all of one version.")
    out = cleanup.RESULTS / f"bench-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    out.write_text(json.dumps({"model": args.model, "effort": ev.EFFORT, "claude_code": version, "arms": versions,
                               "seed": seed, "paired": paired.compared(every, arms),
                               "summary": {a: summary(every, a) for a in arms}, "rows": every,
                               "shared_failures": shared}, indent=1, ensure_ascii=False))
    print(f"\n{out}")


if __name__ == "__main__":
    main()
