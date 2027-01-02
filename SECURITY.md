# Security

Savia2 runs with your user and has no isolation of its own. This page says what it runs, what it stores and what it cannot stop.

## Report a vulnerability

Use [GitHub's private report](https://github.com/gonzalezpazmonica/Savia2/security/advisories/new). Do not open a public issue, and do not include real data. Only the latest version is maintained, by one person, so there is no guaranteed response time.

## What it runs

| Code | When |
|---|---|
| Savia2 and its built-in Cortex | Always |
| The client of the [catalogue](https://github.com/gonzalezpazmonica/open-capability-catalog) and newer editions of [Cortex](https://github.com/gonzalezpazmonica/savia-cortex) | If you choose `review` or `follow` in the setup. With `follow`, **new code runs without asking** |
| npm packages of Cortex, without their install scripts | When an edition of Cortex is adopted |
| The server of a dome | If you connect it |
| Tools you keep with `tool keep`, or bring from the catalogue with `tool bring` | When they are rehearsed, used or chosen as a check. The client asks you before keeping one, before recovering one from the memory and at each use of one that changes things |
| The installer of Cortex, `scripts/install_local.sh` | Only if you choose to create the default memory in the setup, and only if its packages are already there: Savia2 does not download them for it |
| Scripts mentioned by a method | Never by Savia2. Your client may run them, with the permissions you give it |

The default memory can be read whole by every program connected to it. Use it for work data only.

Before adopting an edition, Savia2 rehearses it with synthetic data and records a digest of its code. That finds incompatible or altered editions. **It does not detect malicious code.** Trust in both repositories is yours to decide.

Git only follows `https`, `ssh` and local addresses. The digest covers every file in the code folders, and compiled files are ignored.

## What the client asks you

`.claude/settings.json` holds rules that Claude Code applies by itself when you open it in this folder. They cost nothing and do not depend on the model:

| Rule | For |
|---|---|
| It always asks | Pushing, merging, approving or publishing. Deleting folders, branches, repositories or infrastructure. `sudo`, writing on disks, and passing a script to a shell |
| It refuses | `git push --force`. With `--force-with-lease`, it asks |
| Left out | `Workflow`, `ScheduleWakeup`, `ReportFindings` and `ListAgents`, tools of the client that Savia2 does not use |

The rules read the text of the command. They stop a slip, and not someone who wants to get around them: a script can do inside whatever its name does not say. To change a rule, or to bring a tool back, edit that file. A rule in `deny` cannot be undone from another settings file.

The same file runs two hooks around each question the client asks you, `./savia memory gate` before and after it. Before, a question about a proposal is stopped if it does not show its exact text. Afterwards, your choice is written down, and `memory approve` refuses without your ✓. They run on your computer and only look at questions about proposals and about choices of the catalogue (`./savia cap choose` and `cap outcome`), which change nothing without your ✓. They stop mistakes, not malice: an assistant that can run commands as you can get around them. [How far the check goes](docs/MEMORY.md#from-saying-it-to-saving-it).

## When it uses the network

- To download or update the catalogue and Cortex, from GitHub and npm.
- To load a method from an external repository, through the catalogue. `component use catalog --offline` hides those.
- With `evolution offline` and a local memory, never.

There is no telemetry. **Your AI client does send data to its provider**, including the notes recovered at the start of each session.

## What it stores

The profile in `~/.local/state/savia2/main` has 700 permissions and is **not encrypted**. It can hold the last forty outputs of commands, for up to a day, your tools, proposals waiting for your decision with their whole text, what you answered to them, approved notes waiting to be saved, task goals, evidence and the last seven daily copies of your Cortex. A folder of Markdown has the permissions you gave it.

Each plan shown with `./savia cap plan` also stays in the profile, under `evolve/`: your goal, the jobs, the finish line, the candidates, every text you were asked to approve and the trail of what was done. It does not expire and no command deletes it: remove the folder by hand. The catalogue keeps its own copy of what was chosen, in `~/.capability-catalog/evolution`.

## What it does not stop

- **Instructions hidden in a note, a source or a method.** Invisible text is refused when saving, and notes are labelled as data without authority, but a model can still obey them. The permissions of your client are the real barrier: keep it asking before it publishes, deletes, spends or uses secrets.
- **A tool that lies about its effects.** Savia2 checks its digest, hides your secrets from it and compares the Git state of the repository. It does not confine it. Outside Claude Code, nobody asks before keeping one.
- **Another process of your user.** It can read or change the profile, the receipts and the digests.
- **Other programs in the default memory.** Every program connected to the default memory can read all of it, also what Savia2 saves there. Use it for work data only.
- **A yes written by hand.** Your ✓, both to save a memory note and to choose or note something of the catalogue, is a file in your profile. The question protects you from mistakes and from programs that cannot reach that folder. It does not protect you from whoever can already write there: they can give themselves the yes.
- **Mixing projects in a shared memory.** `memory search` looks everywhere, and so does `memory recall TEXT` outside any project. Give confidential work its own memory.
- **A conclusion drawn from a withdrawn note, in three cases.** Cortex withdraws it with its source, and Savia2 notes its phrase by reading the memory before and after. When the memory is over the limit of one reading, it asks the edition of Cortex instead. It cannot when the edition does not tell either, as one read through its MCP server, and it says so then; nor when another program withdraws the source; nor, through that server, what a conclusion said before it was corrected. The exact text stays refused by Cortex, but the same words under other labels could be saved again, with your yes.
- **Copies already made.** Withdrawing a note does not reach transcripts, old backups or the Git history of a dome.
