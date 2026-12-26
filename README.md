# Savia2

**One operator, a digital brain you keep, and executors you can change.** Savia2 directs the work, maintains your memory in Cortex and finds the right method among more than 4,000 Capabilities. The client you open brings the model. Every important decision should remain explainable, checkable and correctable even if you change provider.

[Quick start](#quick-start) · [Memory](docs/CORTEX.md) · [Catalogue](docs/CATALOG.md) · [Delegation](docs/DELEGATION.md) · [Verification](docs/VERIFICATION.md)

## Quick start

You need Linux, **Python 3.10+** and, for memory, **Node.js 22.16+ with SQLite FTS5**. There is nothing else to install.

```bash
git clone https://github.com/gonzalezpazmonica/Savia2 savia2
cd savia2
./savia demo                      # isolated rehearsal with made-up data
./savia catalog connect --clone   # downloads the open catalogue, about 120 MB
claude
```

If you already have a clone of the catalogue, use `./savia catalog connect --repo PATH`. Without options, it looks next to this folder and in your home.

Inside Claude, type `/savia2` or just talk to it. A good first request:

> /savia2 Rehearse the memory cycle with made-up data. Tell me what is invalidated when a source changes, and what you need to connect my usual Cortex.

Savia2 has no installer, start-up hook or bundled API key, and does not touch your global configuration. The permissions of your client and your system still apply. Other clients read [AGENTS.md](AGENTS.md).

## Decide first where memory lives

| What you want | Do this |
|---|---|
| Try it without touching real data | `./savia demo` uses a temporary folder that is deleted on exit |
| Create your own local space | `./savia cortex init`, or the first note, creates a new database outside the project |
| Work on your current Cortex | [Connect its scope and database](docs/CORTEX.md#connect-the-cortex-you-already-have) before saving anything |
| Review memory in Claude | `/cortex` shows incidents and dependencies without dumping notes |

**Savia2 writes directly** to its own space and to connected destinations in manage mode, with the identity and permissions of your environment. `--read-only` is optional. This repository carries no memory, keys or private connections.

## How it works

```mermaid
flowchart LR
  P([You]) -->|purpose and limits| S[Savia2]
  S <-->|decisions, sources, withdrawals| C[(Cortex)]
  S -->|search and load one method| O[Open Capability Catalog]
  S -->|mandate with a pinned method| E[Executor]
  E -->|exact file| R[Reviewer]
  R -->|evidence per criterion| S
```

A simple question gets an answer from the context available. For a lasting decision, Savia2 looks up the relevant sources. If a method helps, it loads one. For substantive work, it prepares a bounded assignment, lets the executor work and verifies the delivery. A review stops being valid when its source, its method or its file changes.

| Try it in the terminal | What you should see |
|---|---|
| `./savia start` | Memory, catalogue and open tasks, without reading their content |
| `./savia cap search "debug intermittent error"` | Up to five methods, local ones first |
| `./savia cap show debug-root-cause` | One method, as text without authority |
| `./savia cap show /sprint-status` | A command from the earlier Savia, by its usual name |
| `./savia compute < examples/view.json` | The version in force at the close of the day is `basic` |
| `./savia cortex maintenance` | Store capacity, unconfirmed operations and tasks affected by withdrawals |

The CLI does not call models or start paid sessions. Your conversations and agents do use your client's resources; see [Economy](docs/ECONOMY.md).

## Parts you can separate

- **[Cortex](docs/CORTEX.md)** keeps the knowledge. The data core of Savia Cortex is included, and you can connect an independent installation.
- **[Catalogue](docs/CATALOG.md)** connects the [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog). [Six local methods](catalog/README.md) work without it.
- **[Delegation](docs/DELEGATION.md)** keeps the mandate and the evidence in private files. Work can be resumed without the earlier conversation.
- **[Judgement](docs/JUDGEMENT.md)** explains what should survive this version and where to invest next.

## Status

Version 0.2.0, experimental. [Verification](docs/VERIFICATION.md) separates what was run, what was simulated and what is still untested, including behaviour with real models. Coming from 0.1? See [how to keep your memory](docs/CORTEX.md#coming-from-01) and the [changelog](CHANGELOG.md).

[MIT](LICENSE), with [attributions](NOTICE.md). State lives outside the repository. Use `work/` for disposable drafts, and never commit real project data, dumps, keys or transcripts.
