# Savia2

**One operator, a digital brain you keep, and executors you can change.** Savia2 is a small harness that directs the work, keeps your memory in Cortex or in your own dome, and finds the right method among more than 4,000 Capabilities. The client you open brings the model.

Memory and methods evolve in their own repositories, and [Savia2 gains their improvements without changing](docs/EVOLUTION.md).

[Quick start](#quick-start) · [Memory](docs/MEMORY.md) · [Evolution](docs/EVOLUTION.md) · [Catalogue](docs/CATALOG.md) · [Delegation](docs/DELEGATION.md) · [Verification](docs/VERIFICATION.md)

## Quick start

You need Linux, **Python 3.10+** and Git. Cortex also needs **Node.js 22.16+**. There is nothing to install.

```bash
git clone https://github.com/gonzalezpazmonica/Savia2 savia2
cd savia2
./savia
```

The first time, `./savia` opens the setup assistant with three questions:

1. **Where should your memory live?** It offers the Cortex and domes it finds, a new private space or a folder of Markdown.
2. **How should improvements arrive?** Only when you ask (recommended), on their own after a rehearsal, or never.
3. **Which project will you start with?** One name, one or more repositories.

You can leave at any point. It resumes at the step that is missing, and opens again if something breaks later. Inside Claude, Savia2 asks the same as interactive questions in your language, and does so with every later decision that is yours.

```bash
./savia open shop     # Claude Code with every repository of the project
```

To look around first, `./savia demo` rehearses the whole cycle with made-up data and deletes it on exit.

## How it works

```mermaid
flowchart LR
  P([You]) -->|purpose and limits| S[Savia2]
  S <-->|recall, save, withdraw| C[(Cortex or dome)]
  S -->|search and load one method| O[Open Capability Catalog]
  S -->|mandate with its exact method| E[Executor]
  E -->|exact file| R[Reviewer]
  R -->|outcome and lesson| C
  O -.->|new editions, rehearsed| S
  C -.->|new editions, rehearsed| S
```

Every session starts by recovering what the memory knows about the project. Each review leaves its outcome there, and it returns the next time that method is considered. If the memory is not available, what you save waits and is delivered later.

| Try it in the terminal | What you should see |
|---|---|
| `./savia start` | Project, memory, open tasks and improvements adopted |
| `./savia memory recall "release dates"` | What is known about this project and topic |
| `./savia cap search "debug intermittent error"` | Up to five methods, local ones first |
| `./savia cap show /sprint-status` | A command from the earlier Savia, by its usual name |
| `./savia tools catalog` | Every tool of the current edition, including those newer than Savia2 |
| `./savia doctor` | What is installed, connected and pending |

The CLI does not call models or start paid sessions. Your conversations do use your client's resources; see [Economy](docs/ECONOMY.md).

## Several projects and repositories

```bash
./savia project add shop --repo ~/code/shop-web --repo ~/code/shop-api
./savia project add client-x --repo ~/clients/x --memory client-x
```

Nothing is written in your repositories. Savia2 recognises the project by the current folder, or by `--project NAME`. Projects can share a memory, with their notes kept in order, or have [their own](docs/MEMORY.md#one-memory-per-project) when they must not mix.

## What it changes on your computer

It keeps one private profile in `~/.local/state/savia2/main`. It does not touch your global configuration. Inside this folder, a [hook](.claude/settings.json) runs `./savia start` when Claude Code opens a session, and Claude asks you to trust the folder first. Other clients read [AGENTS.md](AGENTS.md).

## Status

Version 0.3.0, experimental. [Verification](docs/VERIFICATION.md) separates what was run, what was simulated and what is still untested, including behaviour with real models. Coming from an earlier one? See [how to keep your memory](docs/MEMORY.md#coming-from-02) and the [changelog](CHANGELOG.md).

[MIT](LICENSE), with [attributions](NOTICE.md). State lives outside the repository. Use `work/` for disposable drafts, and never commit real project data, dumps, keys or transcripts.
