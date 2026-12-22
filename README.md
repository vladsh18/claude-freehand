<div align="center">

# claude-freehand

**The bitter lesson for agents, adapted to Claude Code: a shell, no rules.**<br/>
Built for big projects and multi-agent setups.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-blue)
![macOS | Linux](https://img.shields.io/badge/os-macOS%20%7C%20Linux-lightgrey)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

On Claude Opus 5.5: `27/27 runs solved` · `2.5× fewer input tokens` · `28% less time` · `37% less cost` than a fresh Claude Code · [measured](#measured)

On Claude Opus 5.6: `about 40% less cost per task` than a fresh Claude Code, as many solved · [measured](#measured)

</div>

<p align="center"><img src="docs/figures/architecture.svg" alt="claude-freehand starts the real claude binary with a short prompt and one tool, bash, which reaches the shell and MCP servers, and shows images" width="100%"></p>

[Freehand](https://github.com/microsoft/FreeHand) found that frontier models do better when the harness decides less:
a shell, a meter, and the rest left to the model. `claude-freehand` brings that to Claude Code without patching it. It
starts the **unmodified `claude`** with a ~380-word prompt and one `bash` tool, so your sign-in (subscription
included), slash commands, `-p` and `-c` work as always.

> An independent project, not affiliated with Anthropic or Microsoft.

## Install

Needs Claude Code signed in with Opus access, macOS or Linux with `git`, and Python 3.14+; nothing to `pip install`
([details](docs/features.md#requirements-and-commands)).

```bash
git clone https://github.com/vladsh18/claude-freehand && cd claude-freehand && ./install.sh
```

```bash
claude-freehand                                   # a session, where you would start claude
claude-freehand -p "Fix the failing test"         # a task run to the end
claude-freehand --max-minutes 30 --done "make test" -p "…"   # with a time and a check that must pass
claude-freehand undo                              # put back what the last turn changed
```

When a run ends, it says what it cost against Claude Code, for example:
`claude-freehand: $1.62, 11 min; ~49% cheaper and 11% faster than Claude Code (est.)`

## What changes

| | Claude Code | `claude-freehand` |
|---|---|---|
| **Prompt** | Long, plus plugins, skills, memory | [~380 words](share/prompt.md) describing the runtime, no rules |
| **Tools** | Dozens | One: [`bash`](share/shell.py), which also reaches MCP servers and shows images |
| **Context** | Compacted near the limit | Never trimmed; the model hands over to a fresh session when it chooses |
| **Feedback** | A status line for you | A meter for the model: context, cost, time left, workers, machine load |
| **Parallel work** | Subagents | Workers: `claude-freehand -p` runs the model starts itself, each in its own worktree |
| **Approvals** | Asks, or auto mode | None by default; your `Bash(...)` deny rules still apply |
| **Model** | Any | Opus or stronger |

Your `CLAUDE.md`, skills, settings, hooks and MCP servers carry over; plugins do not load.
[Features](docs/features.md) covers the meter, handoff, workers, undo and MCP.

## Measured

Twelve tasks from `evals/bench.py`, against fresh Claude Code and Claude Code with plugins: nine pass/fail with hidden
graders, three scored on quality. Claude Opus 5.5, three runs per task. At the same pass rate as fresh Claude Code,
claude-freehand read 2.5× fewer input tokens and took 28% less time and 37% less cost.

<p align="center"><img src="docs/figures/bench.svg" alt="Over twelve tasks, three runs each, per run: input tokens claude-freehand 1,885K, fresh Claude Code 4,782K, Claude Code with plugins 9,768K. Wall time: 1,153 s, 1,599 s, 2,588 s. API cost: $3.66, $5.77, $11.07. Pass/fail runs solved: 27, 27 and 26 of 27. Mean quality on the three graded tasks: 0.90, 0.91, 0.92" width="100%"></p>

On Claude Opus 5.6, the same twelve tasks, one run each: claude-freehand cost less on every one, by about 40% per task
on average (95% interval 31–50%) and 29% in total ($4.24 against $5.96), as the dearest tasks save less. Both solved all
nine pass/fail tasks; mean quality on the other three was 0.93 against 0.92. These runs were made just before the model
was told what its context costs ([below](#long-sessions)).

On larger tasks, up to a repository of about 530K tokens and five agents merging their branches, both solved each one,
with claude-freehand reading 1.7× to 4.4× fewer input tokens (one or two runs each):

<p align="center"><img src="docs/figures/scale.svg" alt="Larger tasks, claude-freehand against fresh Claude Code, both solved all: seam (57 files): input tokens 60K against 266K, cost $0.24 against $0.38; backlog (46 files, 15 items): 98K against 374K, $0.39 against $0.58; sprawl (a ~530K-token repo, mean of 2 runs): 333K against 934K, $0.60 against $0.89; seam_split (five agents, a ~530K-token repo): 1,624K against 2,685K, $2.22 against $2.36. One or two runs each" width="100%"></p>

<a id="long-sessions"></a>
In long sessions much of the cost is reading the conversation again. The model is told that price and how to go on in a
fresh session: on Claude Opus 5.6, sorting 60 tickets after reading a long design cost 24% less than before it was told
(12 runs against 14, 95% interval 12–32%), with every ticket sorted right.

Per task results and the behaviour evals are in [Features](docs/features.md#measured).

## Safety

Commands run without approval prompts or a sandbox, as if you typed them. `--permission-mode auto` puts Claude Code's
classifier in front of each one; `--permission-mode manual` asks you. Variables named `*KEY*`, `*SECRET*`, `*TOKEN*`
are removed from commands, but that is not a security boundary: use a container for code you do not trust.
[Deny rules](docs/how-it-works.md#deny-rules) cover commands run indirectly (`bash -c`, `eval`, inline code), not
scripts in files.

## Docs

- [Features](docs/features.md): the meter, handoff, workers, undo, MCP, results, questions, limits
- [Using it on a project](docs/using-on-a-project.md): what carries over, UI checks, wikis, workers
- [How it works](docs/how-it-works.md): every flag, one turn, the evals
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

MIT, see [LICENSE](LICENSE). Parts adapted from Freehand (MIT, Microsoft): [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
