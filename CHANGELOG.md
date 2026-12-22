# Changelog

## Unreleased

- The meter's look at other runs and branches asks git nothing twice, nothing about the others that this run's changes
  cannot meet, and the rest at once. On a repository of 2,900 files with 15 runs going, a line that took 3.3 s takes
  0.9 s (median of five cases), 0.2 s before the run has changed a file; it says the same.
- Deny rules now see the lines before a heredoc: in a command of several lines, all but the first were left out of the
  check. Checking a long command no longer takes time that grows with its square (89 KB: 1.2 s, now 0.04 s).
- The prices of Opus 5.6 are known: its runs showed no cost, and a budget had nothing to count.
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
