# How Savia2 improves without changing

The Open Capability Catalog and Cortex evolve in their own repositories. Savia2 must gain what they learn, keep working when they change, and stay small. This page explains the analysis behind 0.3 and what it guarantees.

## What tied 0.2 to a version

On 26 December 2026 the catalogue merged semantic search and a typed graph. The Savia2 published a few hours earlier answered `blocked: the catalogue client has changed`. That real case, and a review of the code, showed five ties:

| Tie in 0.2 | Consequence | In 0.3 |
|---|---|---|
| It pinned the catalogue's client and stopped when it changed | Each improvement stopped the work until someone stepped in | Each edition is rehearsed and adopted if it meets the contract, when you ask or once a day |
| It pinned two files, and the new client runs four | The pin said less than it promised | Every file of code of the component is pinned. Its npm packages follow its lock file |
| It carried a frozen copy of Cortex | No improvement of Cortex arrived | The copy is only the floor for working offline |
| It knew the operations in advance | New tools were out of reach | Tools are asked of each component when they are needed |
| Its profile depended on the folder, and memory on the model remembering | Moving the folder lost the thread | One profile per person, recall at every start and an outbox |

## The principle

**Savia2 depends on what a component does, never on its version.** All the coupling is in [`s2/contracts.py`](../s2/contracts.py), written as a rehearsal with synthetic data:

- **Catalogue**: it has active Capabilities, search finds, the map places, a method loads and every file can be pinned.
- **Cortex**: it understands a database written by the edition in use, searches, reads and adds; what was withdrawn stays unreadable, the export is sealed and a copy brings back what a note said before it was corrected.

A component can change anything else. Two version numbers of Cortex were still compared until 0.7.1: when they changed, on 29 December 2026, a good edition was refused. Now only what it does counts, in the export, in the answers of its MCP server and in those of `cortex read` and `cortex where`.

```mermaid
flowchart LR
  N[New edition] --> D[Download apart]
  D --> R{Rehearsal with<br/>synthetic data}
  R -->|passes| B[Back up Cortex] --> A[Adopt]
  A --> P[(Previous edition kept)]
  R -->|fails| K[Keep the edition in use<br/>and say why]
  P -.->|rollback| K
```

## What arrives, and how

| Improvement outside | What Savia2 gains | Its change |
|---|---|---|
| New or better methods, routes, languages | Search, map and load return them | None |
| A better search engine | Better results from the same command | None |
| A new tool in the catalogue, Cortex or a dome server | `./savia tools` lists it and `./savia call` uses it | None |
| Cortex reorganises its code | If the fast adapter no longer fits, reading goes through its MCP server | None |
| A new database schema | Adopted only if the new edition reads what the current one wrote | None |
| **The contract itself changes** | The new edition is refused, the current one stays and each session says so | **Needed** |

The last row is the limit. Savia2 has to change only when a component stops doing something in the contract.

## Choose the pace

`./savia setup` asks once, and `./savia component policy` changes it.

- **`review`**, the recommended one, looks for new editions only when you run `./savia component update`.
- **`follow`** does the same once a day, in a separate process that the session never waits for. It **runs new code from those repositories with your user, without asking**. The rehearsal finds incompatibility, not bad intentions. Choose it if you control or trust both repositories and protect their main branch.
- **`offline`** uses the built-in engine and the six local methods, with no network.

| Command | Use |
|---|---|
| `component status` | Edition in use, last check and any edition refused |
| `component update [NAME]` | Look for a new edition now |
| `component rollback NAME` | Return to the previous one. The discarded edition is not taken again |
| `component use NAME --url URL` | Follow a mirror or a fork, for instance in your own GitLab |
| `component use NAME --repo PATH` | Use a working copy of yours. With `follow`, a change in its code is rehearsed again |
| `component drop NAME` | Stop using it |

`start` reports once what was adopted. An assignment in progress keeps the exact method it was given, and `task show` says `newer_method` if there is a better edition. Only a withdrawn, retired or altered method stops it.

## Why it stays small

- No daemon and no dependency to install. A session start takes about 0.2 seconds, with one process for memory.
- Ranking, methods, storage, consolidation and hybrid search belong to the components. Savia2 keeps judgement, mandates and the thread between sessions.
- Tools are listed only when needed, so 11,000 methods and any future tool add nothing to each request.

A change that does not serve one of those three belongs in a component. That is the test before adding a line here.

## What would help from the other side

These are proposals for the component repositories. Savia2 works without them.

1. **Cortex**: a `get` command in its CLI. Savia2 could then retire its adapter, the only place that touches the inside of Cortex.
2. **Both**: run `tests/probe_real.py` from Savia2 in their CI, to know before merging whether an edition will be adopted.
3. **Both**: a `stable` branch if `main` starts to hold unfinished work. `--url` accepts a mirror that only carries it.
