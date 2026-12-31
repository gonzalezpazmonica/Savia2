# Verification of Savia2 0.8.0

## What was checked

| Check | Method and scope |
|---|---|
| CLI and modules | 494 tests on Linux with synthetic data, locally on Python 3.13 and Node.js 22.24. [CI](../.github/workflows/test.yml) repeats them on Python 3.10 and 3.13, with Node.js 22 and 24 |
| Do the tests notice? | Five faults were introduced on purpose. Four were caught; the fifth showed a missing test, now written |
| The case that led to 0.3 | The edition of the catalogue that blocked 0.2 (35c61b4b, semantic search) was adopted by 0.3 |
| Cortex that evolves | On a copy of 745db9e: an internal rename moved reading to its MCP server; a broken edition was refused and saving went on; a later fix was adopted |
| A tool from the future | Added to a copy of the catalogue, it could be listed and called without changing Savia2 |
| Cortex with history | The edition of 29 December 2026 (7f65fcb), adopted by a profile that the built-in engine had started. A note was corrected in Cortex and another withdrawn, a copy was made, and a third was corrected later. Recovering, from an export and from a whole database, brought back what the first one said before and showed neither of the others |
| A real dome | Savia Vaults 0.3.0 over MCP, on 29 December 2026: save, search, recall, correct, withdraw, and a note written by hand used as a source. It is not public, so the automatic tests no longer repeat it |
| Memory that is away | Outage, unknown result and refusal, in Cortex and in a dome. Nothing lost and nothing repeated |
| Setup | Interrupted, failed download, database or dome that disappears, and memories already on the computer |
| From proposing to recovering | Only with public commands, over Cortex and a folder of Markdown: propose, approve, open another session, correct, keep a tool and withdraw its note. In Cortex, also copy, lose the base and recover. What was withdrawn appears in no later answer |
| A profile of 0.6.1 | With notes, a tool, a copy and notes that waited, in Cortex and in a folder. Nothing was lost, what waited asks for approval, and 0.6.1 could use the profile again |
| Tools first | Kept, used, recovered elsewhere, replaced and dropped, in Cortex and in a dome. 14 faults introduced on purpose: 11 were caught, and three showed weak tests, now stronger |
| Tools of the catalogue | The ten first ones, brought from a copy of the real catalogue or found by `how`. Their counts were compared with `wc`, `grep` and Git. The published 0.4.0 also accepts that edition |
| What acts by itself | With Claude Code 2.1.358 and a local server: a long output of 169,000 characters became 164, a file read again became one line, and an agent without a task did not start |
| Safety rules | 20 dangerous commands and 15 harmless ones, with stub programs. 18 stopped and no false alarm. One of the two that passed now has a rule; the other writes over a system file with `>` |
| The trial of tokens | Rehearsed with Claude Code against a local server with scripted answers, so it measured nothing about a real model. Its ten answers were computed again with other programs |
| Permissions | Claude Code 2.1.358 with everything of `./savia` allowed: it still asked before keeping a tool, written in four ways, before recovering one and before using one with `--write` |
| Claude Code | Version 2.1.358 against a local server with made-up answers. The instructions and the output of the session hook reached the model |

**Not checked:** the answers of a real model and [whether it saves tokens](ECONOMY.md#measure-it-with-your-client), whether it proposes everything that deserves it, whether a method of the catalogue improves the result, a dome indexed with embeddings, interactive consent in your installation, and the real cost of a subscription.

## Rehearsal in a container

The published 0.3.0 was installed from the README in an empty container: a user without privileges, no system capabilities, read-only system files and, after the download, no network. All data were made up.

| What was tried | 0.3.0 | 0.3.1 |
|---|---|---|
| Install and set up, with downloads | 10 s | The same |
| 25 sessions saving at once | 25 saved, none repeated | The same |
| 15 processes killed while saving | None lost, none repeated | The same |
| Full disk, no Node, no Git, moved folder, network that hangs | It goes on or says what is missing. What was being saved waits | The same |
| Hostile text, with commands and instructions | Saved as text, nothing ran | The same |
| 1,500 notes | A session starts in 0.2 s | The same |
| Decisions among recent noise | **Hidden** | First |
| Text with the label of another project | **Entered it** | Stays in its own |
| Damaged database | **Lost** | Recovered from the daily copy |
| Damaged configuration | **Every command failed without explaining it** | Named and set aside |
| More than 4,096 notes | **No backup and no new engine** | Both |
| Altered method in the catalogue | **Served** | Refused |

One limit belongs to Cortex: its search compares beginnings of words, so asking for “despliegue” does not find “desplegamos”. With no match, Savia2 returns the main decisions instead.

## Attacks

0.3.1 was attacked on purpose, with made-up data, and 0.3.2 again after the corrections.

| What was tried | 0.3.1 | 0.3.2 |
|---|---|---|
| Addresses that are commands or options of Git | **One ran** | All refused |
| Compiled code planted in the catalogue | **Ran** | Ignored |
| 15 private files, damaged in 9 ways each | **35 of 135 cases failed** | None |
| Memory servers that hang, flood, lie or answer nonsense, 12 kinds | **One blocked it for good, five stopped the session** | It opens, and the note waits |
| 700 commands with random arguments | Not tried | No unexpected failure |
| 80 saves killed at a random moment, in Cortex and in a dome | Not tried | No confirmed note lost, none repeated |
| 14 updates of the catalogue killed at a random moment | Not tried | The edition in use always worked |
| A dome with 20,000 notes | Not tried | A session starts in 1.7 s |

A save killed before it answers may not have been written. These attacks were made by the same author as the code; they are not an independent audit.

## Repeat it

```bash
./savia doctor
./savia demo
python3 -B -m unittest discover -s tests -v
```

Without a compatible Node, the Cortex tests are skipped. The tests against the real catalogue need a clone in your home or in `$SAVIA2_CATALOG`. The test that opens a profile made by the code of `origin/main` needs that reference (`git fetch origin main`) and is skipped without it.

The built-in Cortex has no fields, history or default memory. To run the tests of those, point `SAVIA2_TEST_CORTEX` at a copy of a Cortex that has them, with its dependencies installed:

```bash
SAVIA2_TEST_CORTEX=PATH python3 -B -m unittest discover -s tests
```

CI does it with the latest edition of Cortex for the modules that use the variable.

To check trusted copies of the real components, with their dependencies installed:

```bash
python3 -B tests/probe_real.py --catalog PATH --cortex PATH --vaults PATH/projects/savia-vaults
```

CI does it every week with their latest editions, to notice a break in the contract before you do.

## Measurements

| Operation | 0.2.0 | 0.3.0 | 0.4.0 | 0.6.0 |
|---|---:|---:|---:|---:|
| `./savia start`, configured | 0.2 s without notes | 0.2 s with the notes recovered | Not repeated | Not repeated |
| Rehearse and adopt a new edition of Cortex | Did not exist | 3.8 s, outside the session | Not repeated | Not repeated |
| Text added to Claude Code's first request, before setup | 3,062 bytes | 4,326 bytes, with the hook | 4,271 bytes | −10,528 bytes |
| Lines of Python in `s2/` | 2,252 | 3,665 | 5,001 | 5,325 |

Start times are the median of nine runs and the rehearsal is a single one, on a two-core machine. The size compares an empty folder with this project, both with clean profiles. It counts compact JSON in `system`, `messages` and `tools`, not tokens. Once configured, the notes recovered replace the setup question, up to about 1,600 characters. Repeat it with `python3 -B tests/measure_startup.py`; it needs `claude` in PATH and no account.

## The plan of the catalogue

Measured on 29 December 2026 with commit `fdc9cce96a4ee5a9f59578877064477c9a50bedb` of the catalogue: twelve invented goals, fixed in [the test](../tests/test_evolve_plan.py), with 29 jobs.

| `./savia cap plan` | Result |
|---|---:|
| Jobs with at least one candidate | 25 of 29 |
| Jobs with nobody | 4 of 29 |
| Jobs whose candidates the catalogue itself calls a weak match | 7 of 29 |
| Candidates shown, and how many have an unconfirmed source | 88, 5 |
| Characters of the twelve answers | 20,567 in all, from 1,002 to 2,644 each |

**Whether the candidates help has not been measured.** Having one says that the catalogue found something, not that it is right. The goals and the jobs were written by the same author as the code. Another edition gives other figures, so the test checks the shape of the answer and not these numbers. Repeat them with `python3 -B tests/test_evolve_plan.py measure`.

## Choosing, checking and noting

Measured on 29 December 2026 with commit `fdc9cce96a4ee5a9f59578877064477c9a50bedb` of the catalogue, with `python3 -B tests/test_evolve_pick.py measure`: the whole cycle for the first six invented goals of [the plan test](../tests/test_evolve_plan.py), each with a state of its own. The program took the first candidate with a confirmed source and stood in for the person's ✓ and for the result (`worked` and `failed` in turn). No assistant and no person took part.

| Six cycles | Result |
|---|---|
| Only the chosen method followed, and its result noted | 6 of 6 |
| Characters of the text to say yes to | 387 to 439 |
| Characters of the answer to `choose` | 314 to 539 |
| Characters of the answer to `check`, trail included | 1,828 to 2,121 |

Separately, the last candidate of each job was chosen for all 25 jobs that had one among the twelve goals, several in the same plan: the 25 were accepted, and 3 stayed pending because they did not fit in the catalogue's budget.

What changes in the next plan: after `failed` was noted three times for the method the catalogue had called a sure match for writing a bakery business plan, the plan no longer called it sure, marked it `has failed here before` and showed three more candidates beside it. It was still listed first. The plan of the other two jobs of that goal did not change.

The same command prints all these figures, and [the test](../tests/test_evolve_pick.py) computes them again and fails if they differ, while the catalogue is at that commit.

**Whether the catalogue learns something useful has not been measured.** The results above were invented. Taking the first candidate without judging it chose methods that do not serve the job, such as one for packaging software of an electronic board to choose a marine varnish.

## Deliberate limits

- An instruction file guides the client. Effective permissions belong to the system, the client and the service. An agent with Read is not confined to certain paths by the operating system.
- The private history can be edited by its owner. It is not an immutable audit log. A matching digest and two different names prove neither identity nor independence.
- The rehearsal finds incompatible editions. It does not judge the quality or safety of a method or of new code.
- Savia2 can write in a memory unless it was added with `--read-only`. See the [security notes](../SECURITY.md).
- Restoring a real installation and changing schemas belong to the Cortex project.

[Project instructions](https://code.claude.com/docs/en/memory) · [Skills](https://code.claude.com/docs/en/skills) · [Agents](https://code.claude.com/docs/en/sub-agents) · [CLI](https://code.claude.com/docs/en/cli-reference) · [Status line](https://code.claude.com/docs/en/statusline) · [Cortex batch contract](https://github.com/gonzalezpazmonica/savia-cortex/blob/745db9eadbbe2218c49775869588b14169758c96/src/batch.ts)
