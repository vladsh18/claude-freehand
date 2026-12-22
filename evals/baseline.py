#!/usr/bin/env python3
"""share/baseline.json from bench results: how Claude Code (the claude-clean arm) compared with claude-freehand, task
by task, as ratios of cost, time and input tokens. The launcher's end-of-run estimate reads it.

  python3 evals/baseline.py --arm claude-freehand ~/.local/state/claude-freehand/evals/bench-20261215-210930.json

--arm names the arm of those files that is the claude-freehand meant: a bench may hold several copies of it, and files
of different days different versions under one name. Each task's ratio is the median of claude-clean's runs over the
median of that arm's; the file keeps the median
ratio over the tasks and the middle half of them (the first and third quartiles).
"""
import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

KEYS = {"cost": "api_usd", "time": "seconds", "input_tokens": "input_tokens"}


def ratios(files: list, arm: str) -> dict:
    runs = defaultdict(lambda: defaultdict(list))
    for f in files:
        data = json.loads(Path(f).read_text(encoding="utf-8"))
        for r in data["rows"] if isinstance(data, dict) else data:
            if r.get("is_error"):
                continue
            for name, key in KEYS.items():
                if r.get(key):
                    runs[(r["task"], name)][r["arm"]].append(r[key])
    out = defaultdict(dict)
    for (task, name), arms in runs.items():
        if arms.get("claude-clean") and arms.get(arm):
            out[name][task] = statistics.median(arms["claude-clean"]) / statistics.median(arms[arm])
    return out


def spread(values: list) -> dict:
    xs = sorted(values)
    q = statistics.quantiles(xs, n=4) if len(xs) > 1 else [xs[0]] * 3
    return {"median": round(q[1], 2), "low": round(q[0], 2), "high": round(q[2], 2)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", required=True)
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    found = ratios(args.files, args.arm)
    if not found.get("cost"):
        sys.exit(f"baseline.py: no task has runs of both claude-clean and {args.arm}")
    out = {"tasks": sorted(found["cost"]), **{name: spread(list(v.values())) for name, v in found.items()}}
    path = Path(__file__).resolve().parent.parent / "share" / "baseline.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
