"""Arms compared task by task: the ratio of one arm to another on each task, averaged over the tasks.

A total is decided by the few dearest tasks, and a run of one task says little about another. So each task gives one
number, the difference of the two arms' mean logarithms over its runs, and the tasks are the sample: the ratio is the
geometric mean over them, the interval Student's t at 95%. It says how sure the ratio is on these tasks' like, not on
other work. t is the statistic itself: when a comparison is looked at after each of three repetitions and stopped as
soon as it is clear, the bar is 2.29 rather than 1.96 (Pocock), more with few tasks.
"""
import math
import statistics

# Student's t, two-sided 95%, for 1 to 30 degrees of freedom; past 30 the last is used, a little wide.
T95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
       2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)
KEYS = {"cost": "api_usd", "time": "seconds", "input tokens": "input_tokens"}
NOISY = "speedup"              # the same run of it cost $0.29 to $1.22: its noise hides what the other tasks show


def compare(rows, arm, base, key, task="task"):
    """arm ÷ base on key: {"ratio", "low", "high", "t", "tasks", "left_out"}. A task counts when both arms have a value
    on it; the time of a run stopped at its cap is not how long the task takes, so it is no value."""
    values = {}
    for r in rows:
        v = None if r.get("void") or (key == "seconds" and r.get("capped")) else r.get(key)
        values.setdefault(r[task], {}).setdefault(r["arm"], []).append(v)
    logs, left_out = [], []
    for name, arms in values.items():
        a, b = arms.get(arm) or [], arms.get(base) or []
        if a and b and all(a) and all(b):
            logs.append(statistics.fmean(map(math.log, a)) - statistics.fmean(map(math.log, b)))
        elif a or b:
            left_out.append(name)
    out = {"ratio": None, "low": None, "high": None, "t": None, "tasks": len(logs), "left_out": left_out}
    if logs:
        mean = statistics.fmean(logs)
        out["ratio"] = math.exp(mean)
        se = statistics.stdev(logs) / math.sqrt(len(logs)) if len(logs) > 1 else 0
        if se:
            wide = T95[min(len(logs) - 1, len(T95)) - 1] * se
            out.update(low=math.exp(mean - wide), high=math.exp(mean + wide), t=mean / se)
    return out


def base_of(arms):
    """What the others are compared with: plain Claude Code when it ran, or else the first arm."""
    return next((a for plain in ("claude-clean", "claude") for a in arms if a.partition("@")[0] == plain), arms[0])


def compared(rows, arms, task="task"):
    """{arm: {measure: compare()}} for every arm but the base, with and without the noisy task."""
    base, out = base_of(arms), {}
    quiet = [r for r in rows if r[task] != NOISY]
    for arm in arms:
        if arm == base:
            continue
        out[arm] = {}
        for name, key in KEYS.items():
            out[arm][name] = compare(rows, arm, base, key, task)
            if 0 < len(quiet) < len(rows):
                out[arm][f"{name}, without {NOISY}"] = compare(quiet, arm, base, key, task)
    return out


def cell(c):
    if c["ratio"] is None:
        return "n/a"
    return (f"{c['ratio']:.2f}" + (f" ({c['low']:.2f}–{c['high']:.2f}), t {c['t']:.1f}" if c["t"] is not None else "")
            + f" · {c['tasks']} task(s)" + (f", not {', '.join(c['left_out'])}" if c["left_out"] else ""))


def table(rows, arms, task="task"):
    found = compared(rows, arms, task)
    if not found:
        return ""
    out = ["| Per task, 95% interval | " + " | ".join(f"{a} ÷ {base_of(arms)}" for a in found) + " |",
           "|---|" + "---|" * len(found)]
    for name in next(iter(found.values())):
        out.append(f"| {name} | " + " | ".join(cell(f[name]) for f in found.values()) + " |")
    return "\n".join(out)
