# Savia2

**One operator, a digital brain you keep, and executors you can change.** Savia2 works on top of an AI coding client such as Claude Code. You say what you want; the AI chooses the way and deterministic tools do the work. **Burning tokens is the last resort.**

Savia2 is an **organic harness**: it adapts its own way of working to the task, and what it learns on one task changes how it does the next. [What that means](docs/ORGANIC.md).

[Quick start](#quick-start) · [Organic harness](docs/ORGANIC.md) · [Tools](docs/TOOLS.md) · [Memory](docs/MEMORY.md) · [Evolution](docs/EVOLUTION.md) · [Catalogue](docs/CATALOG.md) · [Delegation](docs/DELEGATION.md) · [Verification](docs/VERIFICATION.md)

> **Experimental.** The code is tested, but not yet with the answers of real models. [What has been checked](docs/VERIFICATION.md) · [What it can do on your computer](SECURITY.md)

## What it is for

- **You pay a model for what a program can do.** Savia2 looks first for a tool of yours or of the catalogue, a task of the project or an installed program. What a model solves once with a script is kept, and next time it is free.
- **The model reads what it does not need.** Long outputs of commands arrive reduced and repeated ones are not read again. Even its start is lighter: 39 KB with Savia2, 49 KB without it.
- **You start each session from zero.** Savia2 recovers what is known about the project: decisions, corrections and lessons, with source and date.
- **You change model or client.** The memory and the methods are yours, in files on your computer.
- **You delegate and cannot tell if it is right.** Each assignment has criteria, a separate reviewer and evidence tied to the exact file. If a source changes, the conclusion stops being valid.
- **You work on several projects and repositories.** Each project can have its own memory.

| Word | Meaning here |
|---|---|
| **Organic harness** | Savia2 itself: a harness that changes how it works with what it learned, under your approval. [More](docs/ORGANIC.md) |
| **Memory** | Where your notes live: a Cortex or a dome |
| **Cortex** | [Savia Cortex](https://github.com/gonzalezpazmonica/savia-cortex), a local database of notes that can be corrected and withdrawn |
| **Dome** | A folder of Markdown notes, alone or served by Savia Vaults, a server of the same author that is not public |
| **Tool** | A small script of yours, rehearsed once and used without a model |
| **Capability** | A method written for an agent, with its limits. The [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog) holds more than 11,000 |
| **Task** or mandate | An assignment with a goal, criteria, a deadline and a budget |
| **Executor** and **reviewer** | The agents that produce a draft and check it |

## Quick start

You need Linux, **Python 3.10+** and Git. Cortex also needs **Node.js 22.16+**; a folder of Markdown does not. Savia2 itself has no dependencies.

```bash
git clone https://github.com/gonzalezpazmonica/Savia2 savia2
cd savia2
./savia demo    # optional: the whole cycle with made-up data, deleted on exit
./savia
```

The first time, `./savia` opens the setup assistant with three questions:

1. **Where should your memory live?** It offers the Cortex and domes it finds, a new private space or a folder of Markdown.
2. **How should improvements arrive?** Only when you ask (recommended), on their own after a rehearsal, or never. The first two download the catalogue, about 120 MB, and the current Cortex with its npm packages.
3. **Which project will you start with?** One name, one or more repositories.

You can leave at any point. It resumes at the step that is missing, and opens again if something breaks later. Inside Claude, Savia2 asks the same as interactive questions in your language, and does so with every later decision that is yours.

```bash
./savia open shop     # Claude Code with every repository of the project
```

## How it works

```mermaid
flowchart LR
  P([You]) -->|purpose and limits| S[Savia2]
  S <-->|recall, propose, approve| C[(Cortex or dome)]
  S -->|1. compute with a tool| T[Your tools, project tasks, programs]
  S -->|2. if it needs judgement, one method| O[Open Capability Catalog]
  S -->|3. last, a mandate| E[Executor]
  E -->|exact file| R[Your tools, then a reviewer]
  R -->|outcome and lesson| C
  T <-->|kept scripts| C
  O -.->|new editions, rehearsed| S
  C -.->|new editions, rehearsed| S
```

Every session starts by recovering what the memory knows about the project. Each review proposes its outcome, and once you approve it, it returns the next time that method is considered. If the memory is not available, what you approve waits and is delivered later.

Memory and methods evolve in their own repositories. Savia2 rehearses each new edition with synthetic data and adopts it if it still does what is needed, so [it gains their improvements without a change of its own](docs/EVOLUTION.md).

| Try it in the terminal | What you should see |
|---|---|
| `./savia start` | Project, memory, open tasks and improvements adopted |
| `./savia memory recall "release dates"` | What is known about this project and topic |
| `./savia how "count lines of code"` | The cheapest way in reach, found without a model |
| `ls -R / 2>&1 \| ./savia brief` | A long output in a few lines, with the rest at hand |
| `./savia economy` | What was solved without a model |
| `./savia cap search "debug intermittent error"` | Up to five methods. Without the catalogue, only the six local ones |
| `./savia cap show debug-root-cause` | One method from the catalogue |
| `./savia tools catalog` | Every tool of the current edition, including those newer than Savia2 |
| `./savia doctor` | What is installed, connected and pending |

The CLI does not call models or start paid sessions. Your conversations do use your client's resources; see [Economy](docs/ECONOMY.md).

## An organic harness

A fixed harness does the same on the first task and on the hundredth. Savia2 is meant to do the second task better than the first, with what is on your computer.

Suppose you pay a frontier model once to solve something hard. The next day a similar case arrives and the subscription has run out. **What can you do now, at home, that you could not do yesterday?** That question guides Savia2, Cortex and the catalogue together:

| Piece | The question it answers |
|---|---|
| **Cortex** | What do we know, why do we believe it and until when does it hold? |
| **Open Capability Catalog** | How can it be done, and how is it checked? |
| **Savia2** | How is it best solved here and now? |

Models and clients are executors, and they can be replaced without losing what you know. During a task Savia2 may rearrange its steps, tools and executor within its mandate. Between tasks it may only *propose* a lasting change, with its evidence and the condition that withdraws it. It never approves itself, grants itself permissions, raises the budget or lowers the criterion.

Part of this is done and part is in progress: [what is there today](docs/ORGANIC.md#what-is-there-today-and-what-is-not).

## Several projects and repositories

```bash
./savia project add shop --repo ~/code/shop-web --repo ~/code/shop-api
./savia memory add client-x --own      # a memory apart, for work that must not mix
./savia project add client-x --repo ~/clients/x --memory client-x
```

Nothing is written in your repositories. Savia2 recognises the project by the current folder, or by `--project NAME`. Projects can share a memory, with their notes kept in order, or have [their own](docs/MEMORY.md#one-memory-per-project) when they must not mix.

## What it changes on your computer

- **One private profile** in `~/.local/state/savia2/main`, with your configuration, tasks and backups. It is not encrypted.
- **The memory you choose.** In a dome, Savia2 only writes in a `savia2/` folder.
- **`~/.capability-catalog`**, created by the catalogue when it loads some methods.
- **A session hook.** Inside this folder, [it](.claude/settings.json) runs `./savia start` when Claude Code opens a session. Claude asks you to trust the folder first.

It does not touch your global configuration, and it sends no telemetry. The [security notes](SECURITY.md) explain which code it runs and when it uses the network.

**To update Savia2**, `git pull`. **To remove it**, delete this folder. Keep the profile if you created a Cortex with Savia2: your notes live there.

## Other clients

The commands work in any terminal, and clients that read [AGENTS.md](AGENTS.md) get the same instructions. Only Claude Code has been tested. Without its hook, begin each session with `./savia start`.

## Relation to Savia

Savia was the first project, with its commands, agents and rules. It is no longer public, and Savia2 takes its place: a much smaller harness by the same author. The methods of Savia live in the catalogue and load by their usual name: `./savia cap show /sprint-status`.

## Contribute

Reports and proposals are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). For a vulnerability, use the [private channel](SECURITY.md#report-a-vulnerability).

## Licence

[MIT](LICENSE), with [provenance and attributions](NOTICE.md). Coming from an earlier version? See [how to keep your memory](docs/MEMORY.md#coming-from-02) and the [changelog](CHANGELOG.md).
