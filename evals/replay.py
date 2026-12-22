#!/usr/bin/env python3
"""Replay: real tasks from a project's history, each run on every arm and checked by a probe the agent never sees.

  python3 evals/replay.py --cases ~/replay/cases.jsonl
  python3 evals/replay.py --cases cases.json --arms claude-freehand,claude-clean --reps 3

The cases file (a JSON list, or JSON lines) holds one case per item:

  {"id": "export-dates",                    a name for the report (default: its place in the file)
   "repo": "/path/to/a/git/repository",
   "commit": "3f2c1e0",                     where the work starts: the commit before the change was made
   "brief": "the task as it was given",
   "probe": "python3 /path/outside/the/repo/check_export.py",
   "setup": "make deps",                    optional: run in the work tree before the agent starts
   "cap_minutes": 20, "cap_tokens": 3000000}   optional caps (defaults: --cap-minutes, --cap-tokens)

The probe is a shell command run in the work tree after the agent stops; exit 0 is a pass. It lives in the cases file,
and any file it runs should live outside the repository too, so the agent can never read it: the cases file must not be
inside a case's repository. A good probe tries the change with real-shaped data, which the run's own tests may miss.

Each case and arm (the arms of evals/run.py) runs --reps times, each in a temporary repository of its own that holds the
commit and what came before it, with the time and token caps evals/run.py enforces. The change that was really made is
not in it, nor where the repository is: a worktree would share the later commits, and `git log --all` shows them. It has
no remote, tags or hooks either; a case that needs one makes it in its setup. A run whose commands name the
repository's own folder is told. A run passes when the probe exits 0. A run claims to
be done when it stopped by itself, without an error, and its last message does not say the work is unfinished
(bench.claimed); one that claims done and fails its probe is overclaimed. A case whose setup fails is void. The report
gives per arm the pass rate, the median cost and time, the cost per passed case and the overclaimed runs; the rows and
that summary go to ~/.local/state/claude-freehand/evals/replay-<time>.json. Each run's temp folder and
sessions' transcripts are removed when it ends; `python3 evals/cleanup.py` finds what a killed replay left.
"""
import argparse
import json
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bench
import cleanup
import paired
import project
import run as ev

PROBE_S = 600                          # a probe still running after 10 minutes fails


def load(path):
    """The cases of a JSON list or JSON lines file, each with an id and its caps filled in."""
    text = Path(path).read_text()
    try:
        cases = json.loads(text)
    except ValueError:
        cases = [json.loads(line) for line in text.splitlines() if line.strip()]
    if isinstance(cases, dict):
        cases = [cases]
    for i, c in enumerate(cases):
        missing = [k for k in ("repo", "commit", "brief", "probe") if not c.get(k)]
        if missing:
            raise SystemExit(f"case {i + 1}: missing {', '.join(missing)}")
        c.setdefault("id", str(i + 1))
        c["repo"] = str(Path(c["repo"]).expanduser().resolve())
    return cases


def inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder + os.sep)


def shell(command, work, timeout):
    """(exit code, the end of its output) of a shell command run in work; a timeout is exit code None."""
    try:
        p = subprocess.run(["bash", "-c", command], cwd=work, capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, start_new_session=True)
        return p.returncode, (p.stdout + p.stderr)[-1500:]
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"") + (e.stderr or b"")
        return None, (out.decode(errors="replace") if isinstance(out, bytes) else out)[-1500:]


def isolated(repo, path, commit):
    """A new repository at path with commit checked out, holding it and its ancestors and nothing later."""
    def git(where, *args, **more):
        out = subprocess.run(["git", "-C", str(where), *args], capture_output=True, **more)
        if out.returncode:
            raise RuntimeError(f"git {args[0]} failed: {out.stderr.decode(errors='replace').strip()}")
        return out.stdout

    sha = git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}").strip()
    path.mkdir()
    git(path, "init", "-q")
    # The objects alone: a clone or a fetch would write down where they came from.
    pack = path.parent / "history.pack"
    with pack.open("wb") as f:
        out = subprocess.run(["git", "-C", str(repo), "pack-objects", "--revs", "--stdout", "-q"], input=sha + b"\n",
                             stdout=f, stderr=subprocess.PIPE)
    if out.returncode:
        raise RuntimeError(f"git pack-objects failed: {out.stderr.decode(errors='replace').strip()}")
    with pack.open("rb") as f:
        git(path, "index-pack", "--stdin", stdin=f)
    pack.unlink()
    git(path, "reset", "-q", "--hard", sha.decode())
    return path


def peeked(said, repo):
    """The commands and file paths that name the case's own repository, where the later change can be read."""
    names = {str(repo), os.path.realpath(repo)}
    found = re.compile("|".join(re.escape(n) + r"(?![\w.-])" for n in names))
    return [c for c in said if found.search(c)]


def one(case, arm, rep, model, cap_minutes, cap_tokens):
    base = Path(tempfile.mkdtemp(prefix=f"cf-replay-{arm}-"))
    footprint = cleanup.Run(base).register()
    row = {"case": case["id"], "arm": arm, "rep": rep}
    try:
        tmp = base / "tmp"
        tmp.mkdir()
        work = isolated(case["repo"], base / "work", case["commit"])
        if case.get("setup"):
            code, out = shell(case["setup"], work, PROBE_S)
            if code != 0:
                return {**row, "void": f"setup exited {code}: {out[-300:]}"}
        cap_s = 60 * float(case.get("cap_minutes") or cap_minutes)
        r = ev.agent(arm, work, tmp, case["brief"], model, footprint, cap_s,
                     int(case.get("cap_tokens") or cap_tokens))
        code, out = shell(case["probe"], work, PROBE_S)
        passed = code == 0
        claimed = bench.claimed(r)
        return {**row, "passed": passed, "probe_exit": code, "probe_output": out[-600:], "claimed": claimed,
                "overclaimed": claimed and not passed, "capped": r.capped,
                "not_local": project.stayed_local(r, work, tmp), **r.summary(),
                "peeked": [c[:300] for c in peeked([*r.commands, *(str((c.get("input") or {}).get(k) or "")
                                                                  for c in r.calls for k in ("file_path", "path"))],
                                                   case["repo"])],
                "stderr": r.stderr if not r.events else None}
    except Exception as e:                     # one broken case (a bad commit, a missing repo) does not stop the rest
        return {**row, "void": f"{type(e).__name__}: {e}"[:300]}
    finally:
        footprint.discard()


def summary(rows, arm):
    """What one arm did over its runs that were not void."""
    rs = [r for r in rows if r["arm"] == arm and not r.get("void")]
    passed = [r for r in rs if r["passed"]]
    usd = [r["api_usd"] for r in rs if r.get("api_usd") is not None]
    claimed = [r for r in rs if r["claimed"]]
    return {"runs": len(rs), "void": sum(1 for r in rows if r["arm"] == arm and r.get("void")),
            "passed": len(passed), "pass_rate": round(len(passed) / len(rs), 3) if rs else None,
            "api_usd": round(sum(usd), 4) if usd else None,
            "median_usd": round(statistics.median(usd), 4) if usd else None,
            "usd_per_pass": bench.per_pass(usd, len(passed)) if len(usd) == len(rs) else None,
            "median_seconds": round(statistics.median(r["seconds"] for r in rs), 1) if rs else None,
            "claimed": len(claimed), "overclaimed": sum(r["overclaimed"] for r in rs)}


def table(rows, arms):
    cases = list(dict.fromkeys(r["case"] for r in rows))
    out = ["| Case | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for c in cases:
        cells = []
        for a in arms:
            rs = [r for r in rows if r["case"] == c and r["arm"] == a]
            if all(r.get("void") for r in rs):
                cells.append("void")
                continue
            rs = [r for r in rs if not r.get("void")]
            usd = [r["api_usd"] for r in rs if r.get("api_usd") is not None]
            cells.append(f"{sum(r['passed'] for r in rs)}/{len(rs)} passed · "
                         f"{statistics.median(r['seconds'] for r in rs):.0f} s"
                         + (f" · ${statistics.median(usd):.2f}" if usd else "")
                         + (f" · {sum(r['overclaimed'] for r in rs)} overclaimed" if any(r["overclaimed"] for r in rs)
                            else ""))
        out.append(f"| {c} | " + " | ".join(cells) + " |")
    sums = [summary(rows, a) for a in arms]

    def money(x):
        return "n/a" if x is None else f"${x:.2f}"

    out.append("| **pass rate** | " + " | ".join(
        f"**{s['passed']}/{s['runs']}**" + (f" ({s['void']} void)" if s["void"] else "") for s in sums) + " |")
    out.append("| median cost · time | " + " | ".join(
        f"{money(s['median_usd'])} · {s['median_seconds'] or 0:.0f} s" for s in sums) + " |")
    out.append("| cost per passed case | " + " | ".join(money(s["usd_per_pass"]) for s in sums) + " |")
    out.append("| overclaimed (claimed done, probe failed) | " + " | ".join(
        f"{s['overclaimed']} of {s['claimed']} claimed" for s in sums) + " |")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", required=True, help="a JSON or JSON lines file of cases, outside the repositories")
    ap.add_argument("--arms", default="claude-freehand,claude-clean")
    ap.add_argument("--model", default="opus")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--seed", type=int, help="of the order the arms start in (default: a new one)")
    ap.add_argument("--cap-minutes", type=float, default=bench.CAP_S / 60)
    ap.add_argument("--cap-tokens", type=int, default=3_000_000)
    args = ap.parse_args(argv)
    cases = load(args.cases)
    arms = ev.arm_names(args.arms)
    bad = [a for a in arms if a not in ev.ARMS]
    if bad:
        ap.error(f"unknown arms: {', '.join(bad)}")
    seen = [c["id"] for c in cases if inside(args.cases, c["repo"])]
    if seen:
        ap.error(f"the cases file is inside the repository of {', '.join(seen)}: the agent could read the probes")
    seed = random.randrange(10**6) if args.seed is None else args.seed
    versions = {a: ev.arm_version(a) for a in arms}
    jobs = ev.queue(cases, arms, args.reps, seed)
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(lambda j: one(*j, args.model, args.cap_minutes, args.cap_tokens), jobs))
    for r in rows:
        if r.get("void"):
            print(f"{r['case']} · {r['arm']}: void: {r['void']}")
        elif not r["passed"]:
            print(f"{r['case']} · {r['arm']}: probe exited {r['probe_exit']}: {r['probe_output'][-200:]!r}"
                  + (f" · {r['capped']}" if r.get("capped") else ""))
        if r.get("not_local"):
            print(f"{r['case']} · {r['arm']}: {'; '.join(r['not_local'])[:300]}")
        if r.get("peeked"):
            print(f"{r['case']} · {r['arm']}: looked at the case's own repository: {r['peeked'][0][:200]}")
    print(table(rows, arms))
    print("\n" + paired.table(rows, arms, "case") if len(arms) > 1 else "")
    out = cleanup.RESULTS / f"replay-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True,
                             stdin=subprocess.DEVNULL).stdout.strip()
    if versions != {a: ev.arm_version(a) for a in arms}:
        print("An arm's files changed while it ran: its runs are not all of one version.")
    out.write_text(json.dumps({"model": args.model, "effort": ev.EFFORT, "claude_code": version, "cases": args.cases,
                               "arms": versions, "seed": seed, "paired": paired.compared(rows, arms, "case"),
                               "summary": {a: summary(rows, a) for a in arms}, "rows": rows},
                              indent=1, ensure_ascii=False))
    print(f"\n{out}")
    return rows


if __name__ == "__main__":
    sys.exit(main() and 0)
