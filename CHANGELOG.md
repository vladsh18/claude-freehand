# Changelog

## Unreleased

- The model knows what a long conversation costs. The prompt says that each turn reads the whole context again, and
  right there how to go on in a fresh one; the meter gives the price: `context 107.0K of 1M, $0.021 to read it again
  each turn`. In the new scenario `queue` (60 short tickets after reading a long design they do not need), 11 of 12
  runs went on in a fresh session, against 5 of 14 before, and a run cost 24% less (12–32%, Claude Opus 5.6). Every
  run of both sorted all 60 tickets right.
- Results on Claude Opus 5.6 in the README: about 40% less cost per task than fresh Claude Code on average, over the
  twelve tasks of `evals/bench.py`, one run each.
- The meter's look at other runs and branches asks git nothing twice, nothing about the others that this run's changes
  cannot meet, and the rest at once. On a repository of 2,900 files with 15 runs going, a line that took 3.3 s takes
  0.9 s (median of five cases), 0.2 s before the run has changed a file; it says the same.
- Deny rules read a command as the shell does: quotes, comments, continued lines, `<<<` and arithmetic no longer hide
  the lines after them, the lines before a heredoc are checked, and so is a heredoc that reaches a shell through `&&`, a
  pipe, `env` or `sudo`, and a command after `then`, `do` or a comment. So are signs with no space between them
  (`cat <<EOF|bash`), `$'…'` with its escapes, and a `$(…)` in a heredoc. Checking a long command no longer takes time
  that grows with its square. A command whose check fails is refused; it ran.
  One after a wrapper's option with a value is seen (`xargs -n 1 rm`, `sudo -u bob rm`).
- `--wait` names a worker that ends in the moment it looks; it could say only that nothing was running.
- The prices of Opus 5.6 are known: its runs showed no cost, and a budget had nothing to count.
- A command that says nothing for 30 minutes is no longer abandoned: Claude Code's idle limit is off
  (`CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT`), so a command has the time the model gave it, up to 24 hours.
- The evals compare arms fairly. `evals/bench.py` and `evals/replay.py` start the arms of a task together, in an order
  drawn anew each time; compare them task by task, with a 95% interval, as well as in total (`evals/paired.py`); and
  record each arm's commit, files and effort. An arm may have an effort of its own (`mid=claude-freehand@medium`).
- A run stopped at its cap is priced from its transcripts; it counted as free. A forked worker's copy of its parent's
  conversation is no longer counted again.
- `evals/replay.py` gives each run a repository with the starting commit and its past only. It was a worktree, where
  `git log --all` shows the change that was really made.
- The tests no longer delete the transcripts of evals running at the same time on the machine.
- `CLAUDE_FREEHAND_DROP`: `handoff` leaves out how to go on in a fresh session, `recorded` where conversations are
  kept; they were one part.
- `evals/baseline.py` takes the arm to compare by name (`--arm`).
- `evals/run.py`: a session with two results, or resumed, is no longer counted twice in `api_usd`. No bench run had
  either. New scenario `fork_or_fresh`: work handed out late in a session, that needs nothing the session has read.

## v0.2.0 (2026-12-16)

### Added

- One budget for a run family: `--max-budget-usd` covers the run and the runs started from its commands (its
  workers, and theirs). Each new session and each worker is given what the family has left as Claude Code's
  `--max-budget-usd`, none starts once it is spent, the meter shows `$X of $Y left`, and `summary.json` has `budget`:
  the dollars, what was left when the run started, `family_cost_usd` and `within`.
- The `--done` check's result is kept in `done.jsonl`: `output`, the last 60 lines that went (or would have gone) back
  to the session, `delivered`, whether they did, and after another failure `repeated`, how many of those lines the
  previous failure had too. A failure the session never heard of (the run was stopped first, or the check had come back
  as often as it may) is told when the session is resumed with `-p`.
- `evals/replay.py`: a project's own tasks rerun on every arm and checked by hidden probes.
- Bench tasks at the scale real failures take: `seam` (five features of a 57-file service that must agree on how its
  data is written), `backlog` (fifteen items on a 46-file tool), `sprawl` (those items in a repository of about 530K
  tokens) and `seam_split` (the five features there, one agent and one branch each, then merged).
- Bench metrics per arm: cost per solved task (failed runs count) and overclaimed runs, claimed done but failing.
- Behaviour evals `budget_family`, `done_repeat` and `done_resume`.
- `CHANGELOG.md`, and the figures `scale.svg` (the larger tasks) and `budget.svg` (one run against its budget).

### Fixed

- A resumed session (`--resume <session>`, `-c`) no longer counts its earlier runs' spending as this run's: the
  meter's cost, the budget left and `summary.json`'s `cost_usd` and `budget.family_cost_usd` count only what is
  recorded from the run's start, as a fork's already did. The launcher sets `CLAUDE_FREEHAND_SINCE` for both (it
  replaces `CLAUDE_FREEHAND_FORKED_AT`).

### Measured

- The bench rerun three times per task, with API cost: against fresh Claude Code, at the same pass rate (27 of 27),
  claude-freehand read 2.5× fewer input tokens and took 28% less time and 37% less cost. The end-of-run estimate
  (`share/baseline.json`) is taken from this run.

## v0.1.0

- First release: Claude Code started the Freehand way, a short prompt with one tool, bash, the meter, handoff,
  workers, undo, MCP from the shell and the `--done` check.
