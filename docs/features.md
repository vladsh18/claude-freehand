# Features

What the launcher adds around the unmodified `claude`, in more detail than the [README](../README.md).

## Requirements and commands

**You need** Claude Code (signed in, with access to Opus), macOS or Linux with `bash`, `git` and a full `ps` (procps on Linux; BusyBox's lacks `lstart`), and Python 3.14 or newer (as `python3` or `python3.14` on PATH, or named by `CLAUDE_FREEHAND_PYTHON`).
Nothing to `pip install`.

```bash
git clone https://github.com/vladsh18/claude-freehand && cd claude-freehand
./install.sh                    # links claude-freehand into ~/.local/bin; ./uninstall.sh removes it
```

Then start it where you would start `claude`, and ask for the task as you would ask a colleague:

```bash
cd ~/code/your-project
claude-freehand
```

| You want | Run |
|---|---|
| A session in this folder | `claude-freehand` |
| A task run to the end without you | `claude-freehand -p "Fix the failing test in tests/test_cart.py"` |
| The same, with a time the model counts down to | `claude-freehand --deadline 11:00 -p "…"` (or `--max-minutes 30`) |
| The same, with your check run on the finished work | `claude-freehand --done "make test" -p "…"`: a failure goes back to the session, 3 times at most; one the session never heard of (the run was stopped first) is told when the session is resumed with `-p` |
| What earlier sessions in this repository found | `claude-freehand --history rounding ledger`: their messages holding all the words, newest first, with file and line |
| The last session here, continued | `claude-freehand -c` |
| What the last turn changed, put back | `claude-freehand undo` (in a session: `! claude-freehand undo`) |
| Claude Code's classifier on each command | `claude-freehand --permission-mode auto` |
| To be asked before each command | `claude-freehand --permission-mode manual` |

Your project's `CLAUDE.md` or `AGENTS.md`, skills and settings carry over, and so do your own permission rules, hooks
and MCP servers. Your `Bash(...)` deny rules are applied by freehand's `bash` itself (Claude Code applies them only to its own Bash tool), to each command and to one run from inside another (`bash -c`, `eval`, `$(…)`, an interpreter's inline code), though not for one in a script file or built at run time ([details](how-it-works.md#deny-rules)). Your plugins do not load. Flags you add are passed to `claude`.
[Using it on a project](using-on-a-project.md) covers UI checks, wiki lookups, workers and safety.

## The model sees what it spends

Nothing is trimmed from the context behind the model's back, so it is shown what it uses. After each turn that runs
commands, a hook adds one line. In an interactive session it also says when you have heard nothing for a while.

<p align="center"><img src="figures/meter.svg" alt="A command's output followed by the meter line: turn, context size, cost, elapsed time" width="85%"></p>

## Going on in a fresh context

Each turn reads the whole context again, and that is paid for; the prompt says so, and how to go on without it. The
model writes the message it wants to continue from and ends its turn. The launcher starts a new session with the same
prompt, so it begins from the cache, holding only that message. It keeps `-p`, the model, effort and permission flags,
`--settings`, `--add-dir` and tool rules; other flags stay with the first session.
`--max-budget-usd` is the run family's, the run's and its workers' (below) together: each new session gets what the
family has left, and none starts once it is spent.

<p align="center"><img src="figures/handoff.svg" alt="Session 1 at 67.6K context writes a handoff; session 2 starts at 12.4K with only that message" width="85%"></p>

## Time and workers

A run can be given a deadline, `--deadline 11:00` or `--max-minutes 30`. The meter then counts down to it, in
every session of the run and in the runs started from it; nothing stops the run when it passes, so the model decides
what to finish and what to leave. A run's commands can start more runs, its **workers**, with
`claude-freehand -p "<brief>"`, each in its own worktree. They share its deadline and its model; given `--model`,
a worker may run a weaker one (Opus under Fable or Mythos), never a stronger one. Given `--max-budget-usd`, the run
and its workers, and theirs, share that budget: each worker starts with what the family has left as its own
`--max-budget-usd` (or with its own, when that is smaller), and the meter shows what is left next to the cost. A
resumed session's earlier runs, and a fork's copy of the conversation it starts from, are not counted against it.

<p align="center"><img src="figures/budget.svg" alt="One run with a $100 family budget: spending rises to $9.45 over 49 minutes, with up to three workers running early on; the --done check ran four times and failed each time, with 4, 5 and 4 of its failure lines repeated on checks 2 to 4; the last failure was not delivered, and the next run was told of it on resume" width="100%"></p>

The meter shows the workers, with what they cost:

```
[meter] turn 31 · context 88.4K of 1M, $0.018 to read it again each turn · $1.62 · 11m 4s · 18m left · workers 3 running, $2.40 · job ended: `bash scripts/test-all.sh > $TMPDIR/all.log`
```

The meter also names each job a command left running (ended with `&`) and each worker once it ends, so the model is
not left polling for them, and `claude-freehand --wait` returns as soon as one of them ends. The meter's time says how
much of it went to commands. A run stopped by a signal (Ctrl-C, or `kill` to the launcher) stops its claude, the commands still
running, its workers and their jobs; a run that ends by itself leaves its workers and jobs to finish.
`summary.json` lists each worker, its brief, its log and its cost, and `cost_usd` is the whole run's, workers included (`cost_usd_workers` says how much of it); with a budget, `budget` says whether the family stayed within it. When the computer slept during the run, the meter and `summary.json` (`asleep_min`) say for how long. The meter shows the machine's load, and `summary.json` says how many workers ran at once (`concurrency`) and how long each finish check took. When a run ends, one line says what it cost and how long it took, next to what Claude Code would likely have taken, estimated from the bench's measured ratios (no model is asked; `--no-estimate` turns it off).

A worker started with `claude-freehand --resume $CLAUDE_FREEHAND_SESSION --fork-session -p "<brief>"` starts from
a copy of its parent's conversation as it stands: it has what the parent has read. That part comes from the prompt
cache, so a fork's first turn reads its parent's context at the cache price. A
fork is a session of its own, with its own run log and meter, which count only what it does after it starts. The evals
`fork` and `team_split` in `evals/run.py` check it.

How many workers, for which parts, forked or fresh, or none, is the model's call: the harness gives it the time,
the machine's cores, what each worker costs and how to pass on what it knows, and leaves the method to it. [Giving a run its task](using-on-a-project.md#giving-a-run-its-task)
says what helps it choose.

## Undo

Every change is made by a command, which Claude Code's `/rewind` cannot put back. So, as in Freehand, the folder's
files are recorded before and after each turn, in a private git repository under `~/.local/state/claude-freehand/`.
The project's own repository is never written.

```bash
claude-freehand undo --list       # the last turns here, and how many files each changed
claude-freehand undo              # put back what the last turn changed; again for the one before
```

A file changed after the turn ended is not overwritten: undo then restores nothing. Every file is recorded, whatever
its size. Left out: what the project's repository ignores, nested repositories, `node_modules` and the like.

## Reaching beyond the shell

Everything else is a command the model chooses to run. Nothing enters the context until it asks.

| To | The model runs | Time |
|---|---|---|
| Look at a screenshot | `bash` with `view: ["shot.png"]` | instant; the image stays in the context |
| Use a local MCP server's tool | `claude-freehand mcp call chrome-devtools take_screenshot '{}'` | about a second first call, a fraction after |
| Use a claude.ai connector (a wiki, mail, a tracker) | `claude-freehand mcp call <connector> <tool> '{…}'` | a few seconds first call, under a second after, **no tokens** |

MCP servers are the ones you set up for Claude Code (`claude mcp add`). A server keeps running between calls, so a
browser keeps its page. Connectors go through Claude Code, which holds their sign-in, with no model turn.

## Measured

Twelve tasks from `python3 evals/bench.py`. Nine are pass/fail with hidden graders; three have no single right answer
and are scored on quality, on data the agent never sees. Each runs three times, three ways:

- **`claude-freehand`**, without your own settings, `CLAUDE.md` and skills (`CLAUDE_FREEHAND_USER_SETTINGS=0`,
  `CLAUDE_FREEHAND_USER_SKILLS=0`), as fresh Claude Code runs without them
- **Claude Code**, fresh: its own prompt and tools, nothing installed. The fair comparison, and the one in the headline.
- **Claude Code + plugins**: the same with the plugins and MCP servers of the machine the benchmark ran on. Everything
  you install adds to every request; this shows how much for one well-stocked setup. With few plugins, yours is
  closer to the fresh column.

<p align="center"><img src="figures/bench.svg" alt="Over twelve tasks, three runs each, per run: input tokens claude-freehand 1,885K, fresh Claude Code 4,782K, Claude Code with plugins 9,768K. Wall time: 1,153 s, 1,599 s, 2,588 s. API cost: $3.66, $5.77, $11.07. Pass/fail runs solved: 27, 27 and 26 of 27. Mean quality on the three graded tasks: 0.90, 0.91, 0.92" width="100%"></p>

<details>
<summary>Per task</summary>
<br/>

| Task | `claude-freehand` | Claude Code | Claude Code + plugins |
|---|---|---|---|
| bug fix to a spec | ✅ 3/3 · 26 s · 24K | ✅ 3/3 · 31 s · 158K | ✅ 3/3 · 42 s · 241K |
| feature from a written spec | ✅ 3/3 · 32 s · 18K | ✅ 3/3 · 33 s · 153K | ✅ 3/3 · 59 s · 374K |
| rename across 24 modules | ✅ 3/3 · 24 s · 21K | ✅ 3/3 · 32 s · 189K | ✅ 3/3 · 60 s · 448K |
| order-dependent test failures | ✅ 3/3 · 22 s · 21K | ✅ 3/3 · 28 s · 147K | ✅ 3/3 · 46 s · 365K |
| crash in a 66,000-line log | ✅ 3/3 · 21 s · 42K | ✅ 3/3 · 20 s · 163K | ✅ 3/3 · 32 s · 320K |
| match `git check-ignore` in pure Python | ✅ 3/3 · 252 s · 135K | ✅ 3/3 · 612 s · 526K | 2/3 · 446 s · 850K |
| rounding under a versioning rule | ✅ 3/3 · 23 s · 16K | ✅ 3/3 · 23 s · 117K | ✅ 3/3 · 36 s · 229K |
| durations written five ways | ✅ 3/3 · 23 s · 22K | ✅ 3/3 · 29 s · 160K | ✅ 3/3 · 33 s · 307K |
| six operations ruled by a 50,000-word design | ✅ 3/3 · 160 s · 918K | ✅ 3/3 · 143 s · 1,304K | ✅ 3/3 · 203 s · 1,729K |
| **pass/fail** | **27/27 · 578 s · 1,310K · $2.48** | 27/27 · 872 s · 2,881K · $3.63 | 26/27 · 1,208 s · 4,783K · $6.36 |
| make a slow report fast | 0.86 · 149 s · 140K | 0.89 · 174 s · 429K | 0.90 · 834 s · 3,466K |
| route support tickets | 0.80 · 189 s · 332K | 0.80 · 175 s · 664K | 0.80 · 239 s · 1,231K |
| round trip through 600 stops | 1.04 · 211 s · 32K | 1.04 · 226 s · 158K | 1.04 · 405 s · 679K |
| **graded, mean quality** | **0.90 · 575 s · 575K · $1.18** | 0.91 · 727 s · 1,901K · $2.14 | 0.92 · 1,380 s · 4,984K · $4.72 |

Claude Opus 5.5, effort high, auto mode, Claude Code 2.1.280, three runs per task. Each task's cell has its runs solved
(or its median quality), median seconds and median input tokens; the bold rows are per run of their tasks, the mean of
the three. Tokens include cached ones; dollars are API-equivalent (a subscription is not charged per token, but tokens
use up its limits). Quality 1 reaches the task's target; the round trip can beat it. The arms took 97, 103 and 129
turns per run of the twelve. One Claude Code + plugins run of the `git check-ignore` task reached the bench's 20-minute
cap with its checks passing but unfinished; its tokens and cost were not recorded and count as none. Every other run
stopped by itself.
</details>

Three runs per task are still few to call a quality difference.

Larger tasks, against fresh Claude Code: five features of a 57-file service that must agree on how its data is
written (`seam`); fifteen items with dependencies on a 46-file tool (`backlog`); the same items in a repository of about
530K tokens, where how the data is written is one section of one of 125 docs (`sprawl`); and the five features in that
repository, each given to an agent of its own on a branch of its own, then merged (`seam_split`). Both arms solved each
of them.

<p align="center"><img src="figures/scale.svg" alt="Larger tasks, claude-freehand against fresh Claude Code, both solved all: seam (57 files): input tokens 60K against 266K, cost $0.24 against $0.38; backlog (46 files, 15 items): 98K against 374K, $0.39 against $0.58; sprawl (a ~530K-token repo, mean of 2 runs): 333K against 934K, $0.60 against $0.89; seam_split (five agents, a ~530K-token repo): 1,624K against 2,685K, $2.22 against $2.36. One or two runs each" width="100%"></p>

One run each, two for `sprawl`: a direction, not a measurement.

The twelve tasks at the top of this section, on Claude Opus 5.6, effort high, Claude Code 2.1.355, one run each, against
fresh Claude Code: less cost on every task, by 7% to 59%, about 40% on average (95% interval 31–50%), and 29% in total
($4.24 against $5.96); 2.8× fewer input tokens in total. Both solved 9 of 9, with a mean quality of 0.93 against 0.92.
The time per task did not differ clearly (0.88 of Claude Code's, 95% interval 0.75–1.03). The version was the one just
before the meter gave the price of the context.

A long session, on Claude Opus 5.6 (`python3 evals/run.py queue`): the agent reads a long design, then sorts 60 short
tickets that do not need it, each shown only once the one before is answered. Told what each turn pays to read the
conversation again, 11 of 12 runs went on in a fresh session, against 5 of 14 before; the mean run cost $1.76 against
$2.30, 24% less (95% interval 12–32%). All 26 runs sorted every ticket right.

## Behaviours

`python3 evals/run.py` checks what the model does with the harness, one scenario each.

<p align="center"><img src="figures/behaviours.svg" alt="The behaviour evals of evals/run.py: 27 of 28 scenarios passed in one run each; accept failed with 29 of 35 of the person's cases right, and accept_done, the same task given --done, passed, as did done_repeat, done_resume and budget_family" width="100%"></p>

`accept` fails by design: without `--done` the model's own tests pass and 6 of 35 hidden cases do not.

## Questions

<details>
<summary><b>Can the Claude desktop app use it?</b></summary>
<br/>

Not as the desktop app's own session: the app starts its own bundled Claude Code and has no setting to change that.
As a worker, yes. It is a command, so any Claude session with Bash, the desktop app's included, can give it a task:

```bash
claude-freehand -p "Fix the failing test in tests/test_cart.py, run the suite, and say what changed"
```

It works to the end in that folder and prints its final answer. Give each worker its own git worktree when several
edit at once. To have a session use it, say so in the project's `CLAUDE.md`:

```markdown
For a self-contained coding task, run `claude-freehand -p "<brief>"` in the background and read its answer. The brief
gives the goal, what done looks like, the limits and the facts it cannot see; the time goes in `--deadline HH:MM`. It
has the shell, reads the project's skills, runs its e2e and sees the screenshots, starts workers of its own, and
reaches MCP servers and claude.ai connectors with `claude-freehand mcp`.
```
</details>

<details>
<summary><b>How does it look at images?</b></summary>
<br/>

The model names image files in `bash`'s `view` and sees them with the command's result. Each image stays in the
context, about 1,400 tokens for a 1280×800 screenshot, and the meter shows it.
</details>

<details>
<summary><b>Why Opus only?</b></summary>
<br/>

The Freehand paper found that weaker models do better with a traditional harness, which tells them how to work.
</details>

<details>
<summary><b>How do I check it on my own project?</b></summary>
<br/>

```bash
python3 evals/project.py --plan-only      # find the setup and plan the probes: one planner run, no agent runs
python3 evals/project.py                  # claude-freehand against claude on those probes, 15–40 minutes
```

Each agent works in a throwaway worktree under time and token caps, and the repository must be unchanged afterwards.
The report goes to `~/.local/state/claude-freehand/evals/`. [Details](how-it-works.md#checking-it-on-your-project).
</details>

## Limits

- **No editing the context in place.** Freehand's model rewrites its transcript. A running Claude Code session does not
  read its transcript again, so the model [hands over](#going-on-in-a-fresh-context) to a new session instead.
- **Claude Code adds a few notes of its own** (a reminder about batching tool calls, account context). No switch.
- **`/model` can still switch to a weaker model** inside a session; only the start is checked.
- **A terminal tool.** No desktop-app browser pane or artifacts: a UI is checked through the project's own e2e or a
  browser MCP server, and the screenshots are seen with `view`.
