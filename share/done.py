#!/usr/bin/env python3
"""The --done check's results, for the launcher: the message a failure sends back to the session, and the record of
each run of the check in done.jsonl of the run's log, with the lines that went, or would have gone, back.

A record waits in the run folder (done.rec) until the session hears of it or the run ends, so that a run stopped by a
signal during or right after a failing check still keeps it, with delivered false. A later `--resume` of the session
reads it from there (`note`). A failure after another in the same run says how many of its lines the previous
one's had too (`repeated`), compared after stripping whitespace, empty lines left out.

  done.py check <run folder> <command> <exit> <seconds> <time> <times>
                       the output in done.out of the run folder: done.msg (a failure's message) and done.rec;
                       a failure's lines also in done.prev, for the next
  done.py deliver <run folder> <log folder or ''> <1 | 0>
                       done.rec to done.jsonl, with whether a failure's message reached the session
  done.py note <runs folder> <session id>
                       for a -p resuming that session: what the check said after it last ended, if it failed and the
                       session never heard of it
"""
import json
import sys
import time
from pathlib import Path

TAIL = 60                                         # the last lines of the output that go back to the session


def tail(path: Path) -> list:
    try:
        return path.read_text(errors="replace").splitlines()[-TAIL:]
    except OSError:
        return []


def took(seconds: int) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s}s"


def fenced(lines: list) -> str:
    return "```\n" + "\n".join(lines) + "\n```"


def repeated(lines: list, before: list) -> int:
    """How many of these lines were in the previous failure's too."""
    seen = {x.strip() for x in before if x.strip()}
    return sum(1 for x in lines if x.strip() and x.strip() in seen)


def check(run_dir: Path, command: str, code: int, seconds: int, n: int, times: int) -> None:
    lines = tail(run_dir / "done.out")
    record = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "command": command, "exit": code, "seconds": seconds,
              "output": "\n".join(lines)}
    if code:
        msg = (f"`{command}` exited {code} after {took(seconds)} (time {n} of {times} it comes back). "
               f"The last lines of its output:\n\n{fenced(lines)}")
        prev = run_dir / "done.prev"
        if prev.exists():
            record["repeated"] = repeated(lines, prev.read_text(errors="replace").splitlines())
            msg += (f"\n\n{record['repeated']} of these lines {'was' if record['repeated'] == 1 else 'were'} also in "
                    "the previous failure.")
        prev.write_text("\n".join(lines) + "\n", encoding="utf-8")
        (run_dir / "done.msg").write_text(msg + "\n", encoding="utf-8")
    tmp = run_dir / ".done.rec"
    tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    tmp.replace(run_dir / "done.rec")


def deliver(run_dir: Path, log: str, delivered: bool) -> None:
    pending = run_dir / "done.rec"
    try:
        record = json.loads(pending.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if record.get("exit"):                      # a passing check sends nothing back
        record["delivered"] = delivered
    if log and Path(log).is_dir():
        with open(Path(log) / "done.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    pending.unlink(missing_ok=True)


def lines(path: Path) -> list:
    try:
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    except (OSError, ValueError):
        return []


def note(runs: Path, session: str) -> str:
    """The last run whose last session is this one: if its check's last record failed and was not delivered, a
    paragraph saying so, with the command, its exit and its output."""
    found = []
    for launch in runs.glob("*/launch.json"):
        try:
            data = json.loads(launch.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        handoffs = [h.get("to") for h in lines(launch.parent / "handoffs.log") if h.get("to")]
        if (handoffs[-1] if handoffs else data.get("session_id")) == session:
            found.append((launch.stat().st_mtime, launch.parent, data))
    if not found:
        return ""
    _, log, data = max(found, key=lambda f: f[0])
    checks = lines(log / "done.jsonl")
    last = checks[-1] if checks else {}
    if not last.get("exit") or last.get("delivered") is not False:
        return ""
    where = f" in {data['cwd']}" if data.get("cwd") else ""
    return (f"After this session last ended, the framework ran `{last.get('command')}`{where}: it exited "
            f"{last['exit']} after {took(last.get('seconds') or 0)}. That result has not been in this conversation "
            f"before. The last lines of its output:\n\n{fenced(str(last.get('output') or '').splitlines())}")


def main() -> None:
    what, rest = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if what == "check" and len(rest) == 6:
        check(Path(rest[0]), rest[1], int(rest[2]), int(rest[3]), int(rest[4]), int(rest[5]))
    elif what == "deliver" and len(rest) == 3:
        deliver(Path(rest[0]), rest[1], rest[2] == "1")
    elif what == "note" and len(rest) == 2:
        text = note(Path(rest[0]), rest[1])
        if text:
            print(text)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
