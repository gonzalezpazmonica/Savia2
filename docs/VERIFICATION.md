# Verification of Savia2 0.2.0

## What was checked

| Check | Method and scope |
|---|---|
| CLI and modules | 42 tests on Linux with synthetic data, locally on Python 3.13 and Node.js 22.24. [CI](../.github/workflows/test.yml) repeats them on Python 3.10 and 3.13, with Node.js 22 and 24 |
| Built-in Cortex | The real engine creates the database, observes, searches, corrects and withdraws. Transactions, receipts, withdrawal mark and sealed export are checked. After restoring an old backup elsewhere with the current mark and journal, the withdrawn note stays hidden and the independent one is available |
| Failure after confirming | A simulated exception after the transaction leaves the operation unconfirmed. Reconciling recovers a single record |
| Separate Cortex | The real MCP server over stdio and the CLI of revision 745db9e, with a temporary identity and database |
| Memory from 0.1 | A database created by 0.1.0 was connected, searched and written from 0.2.0 |
| Open catalogue, synthetic | Pinned client, changed method, withdrawn or retired Capability, former names, links that leave the clone, long method, offline mode and update with affected tasks |
| Open catalogue, real | Commit c85424c5: search, map, loading of the three origins (catalogue, Savia and an external repository), mandates, and a digest for each of its 4,110 Capabilities |
| Claude Code | Version 2.1.358 against a local server with made-up answers. The project instructions were loaded, and the sample guide was not |

**Not checked:** the answers of a real model, whether a method of the catalogue improves them, interactive consent in your installation, versions not listed, and the real cost of a subscription. No account or remote inference was used.

## Repeat it

```bash
./savia doctor
./savia demo
python3 -B -m unittest discover -s tests -v
```

Without a compatible Node, the Cortex tests are skipped. Without a clone of the catalogue in the [usual places](CATALOG.md#connect), so are the tests against the real one.

To test a trusted copy of Cortex with its MCP dependencies installed, run `python3 -B tests/probe_mcp.py --repo ../savia-cortex`. It executes that repository's code against a temporary database.

## Measurements

| Operation | 0.1.0 | 0.2.0 |
|---|---:|---:|
| Save a batch of ten notes and read them back | 1.48 s | 0.34 s |
| Text added to Claude Code's first request | 2,761 bytes | 3,062 bytes |
| Methods within reach | 6, plus an index without content | 6, plus 4,110 that can be loaded |

Times are single runs on a two-core machine. The size compares an empty folder with this project, both with clean profiles. In 0.2.0 it was 47,212 bytes against 50,274, twice; the 0.1.0 figure comes from its own documentation, with the same client. It counts compact JSON in `system`, `messages` and `tools`, not tokens. Repeat it with `python3 -B tests/measure_startup.py`; it needs `claude` in PATH and no account.

## Deliberate limits

- An instruction file guides the client. Effective permissions belong to the system, the client and the service. An agent with Read is not confined to certain paths by the operating system.
- The private history can be edited by its owner. It is not an immutable audit log. A matching digest and two different names prove neither identity nor independence.
- Pinning detects changes. It does not judge the quality or safety of a method.
- Manage mode covers the selected scope. A remote server that only reads or proposes needs its own authorised way of writing.
- Restoring a real installation and changing schemas belong to the Cortex project.

[Project instructions](https://code.claude.com/docs/en/memory) · [Skills](https://code.claude.com/docs/en/skills) · [Agents](https://code.claude.com/docs/en/sub-agents) · [CLI](https://code.claude.com/docs/en/cli-reference) · [Status line](https://code.claude.com/docs/en/statusline) · [Cortex batch contract](https://github.com/gonzalezpazmonica/savia-cortex/blob/745db9eadbbe2218c49775869588b14169758c96/src/batch.ts)
