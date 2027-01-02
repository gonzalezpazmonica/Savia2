# Changelog

## Unreleased

### Added

- Variants: an approved note can say which kept tool, at which exact digest and with which settings, serves a task in a declared scope. `./savia how TASK --scope KEY=VALUE` says in one line which one and why, or why each was left out; `variant run` checks it by identifier before using it, falls back when it fails, and sends a scope without one to review. `task create --variant ID --scope KEY=VALUE` gives it to a mandate. [Variants](docs/ORGANIC.md#variants-a-lasting-change-you-approve)
- `./savia memory recall TEXT`, with a Cortex that has `cortex context`, gives the context of the task instead of cut notes: claims with their support and what they depend on, objections beside what they dispute, what waits for a condition marked as not operative, and claims without enough support marked as such. Within a project it also searches by words, as before, for what the packet does not bring (notes of no project, older labelled ones, the start when nothing matches): two readings of Cortex, and one without a project. `omitted` counts what is really not shown. `how` keeps the state, each objection in force with what it disputes and the references it rests on, and says in `unread` what it could not read. [The context of a task](docs/MEMORY.md#the-context-of-a-task)
- A task can name whom its result affects (`task create --affects ID`, opaque identifiers). While one of them has a current constraint, a note approved as any other that begins with `[constraint:ID]`, `task review` and `task show` answer `unresolved_constraint` and `viable: false`, with the reference, even if the criteria are met. Withdrawing the note removes the signal. The lesson of such a review and the lists of tasks say it too. The reason is never asked or stored. [Whom the result affects](docs/DELEGATION.md#whom-the-result-affects)

### Changed

- With the built-in Cortex, a folder of Markdown or an edition without `cortex context`, `recall TEXT` works as before and says `reduced_context`. An edition adopted before is told to be rehearsed again.
- After `how`, `memory recall` or `memory read` show a preference or a decision, `task create` shows it and asks which of them decided the choice (`--decided-by REF`, or `none`) before creating anything. Those are bound to the mandate with their version and scope, up to three references in all, `--source` included; any beyond that are named as unbound, and changing one of them does not stop the task. Correcting or withdrawing a bound one blocks the task, which then shows no text of it and asks what matters now. A preference or decision given with `--source` is bound too. Every criterion read in the last 24 hours is offered, however many. A task made without reading the memory, and with none of them as a source, behaves as before. When the intent finds nothing, `how` now searches by the words given with `--said`, and, without a context packet, shows criteria first: three notes at most, and only those count as read. With a context packet, the notes, objections and waiting notes it shows and the notes behind its claims count as read, and their class is asked when the task is made. The note of a variant or of a tool is never offered or bound as a criterion. A review lesson whose task used a withdrawn note is no longer quoted when it is proposed, listed, recalled or read, and one that lost a preference or decision is not saved with a digest seen before. `memory impact` and `memory maintenance` name the tasks that left such a note unbound. [The criteria that decided the choice](docs/DELEGATION.md#the-criteria-that-decided-the-choice)
- When a note is withdrawn or corrected through Savia2, the outputs that `./savia brief` kept are deleted: any of them could repeat it.
- `./savia call memory` no longer quotes a review lesson that the other readings withhold, nor a claim that rests on it, also with the server of a dome.

## 0.8.0 · 2026-12-30

**One memory for your programs, history for your notes and a full improvement cycle.**

### Added

- One memory for all your programs: with an edition of Cortex that has `cortex where`, `./savia setup` offers your default memory first, or to create it, and `memory add NAME --shared` connects it. It is for work data only: every connected program can read all of it. Savia2 signs its notes there with its own identity, shows which program saved the others, and never copies or recovers that memory.
- With a Cortex that keeps history, correcting a note keeps what it said before, and one note can replace up to twenty (`memory correct --also ID=VERSION`). Each proposal says whether the old text is kept or erased, and a withdrawal says how many earlier versions are erased with it.
- `memory read ID --history` shows what a note said before, when Cortex keeps it. It is never shown without the option. The history of a withdrawn note says that it was withdrawn.
- With a Cortex that keeps kind and project as fields, a new note is saved with a clean text. The rehearsal of the engine decides it; the built-in Cortex and a folder of Markdown keep the labels as before.
- Notes that other programs saved in the same memory come at the start: those of the project and those of no project. The start says how many older notes still carry their project in the text, and `./savia memory recall '[labels]'` proposes to move them, up to four at a time, each with your yes.
- `./savia cap plan GOAL --job "field: job" --done-when "…"` shows, for one to four jobs, the candidates of the open catalogue, where each one comes from and which jobs are left without one. It activates and chooses nothing. [What a goal could use](docs/TOOLS.md#see-what-a-goal-could-use)
- `./savia cap choose`, `cap check` and `cap outcome` close the cycle: one candidate, or none, for one job of a plan; the finish line; and how it went, in your word. Nothing changes without your ✓ under the exact text, which only Claude Code can record for now; it does not stop [whoever can already write in your profile](SECURITY.md#what-it-does-not-stop). `cap show ID --plan PLAN` tells the catalogue that a chosen method was read, and the trail says so, or says `unconfirmed` when the catalogue does not show it as read. [Choose, check and note how it went](docs/TOOLS.md#choose-check-and-note-how-it-went)

### Changed

- Who already has a space of its own keeps it. The start says that there is also a default one and gives the Cortex command that shows what joining them would do. Savia2 does not run it.
- A new engine does not copy the default memory, nor a connected folder that could be it, and says so.
- A withdrawn phrase is recognised under another project or class, however many labels were typed in front of it, with the built-in Cortex too and after `component rollback cortex`. Withdrawing a note also keeps out what its earlier versions said, and what a program had concluded from it, which Cortex withdraws with it.
- An edition of Cortex read through its MCP server keeps the codes of its errors, still starts with `start`, searches the project and finds the kept tools of a project. An edition adopted before `cortex read` is told to be rehearsed again.
- No number decides for the answers of `cortex read` and `cortex where` either: what they hold does.
- `./savia call catalog evolve` is refused, with or without `--write`: that tool can change the state of the catalogue. To run another tool of the catalogue that declares that it writes, `call catalog` asks for `--write`; loading a method is one with the catalogue of 29 December 2026.
- Loading a method, with `cap show` or `call catalog load_capability`, no longer marks it as read in any project of the catalogue, and `call catalog` refuses a `project`. With temporary files inside a repository, `cap plan` no longer takes the state of that repository for its own.

## 0.7.1 · 2026-12-30

**Update if you follow the newest Cortex.** 0.7.0 refuses its edition of 29 December and goes on with the one in use, because it compared two version numbers that changed.

- Savia2 no longer looks at the version of the export of Cortex, nor at that of its MCP answers. What they do is rehearsed before adopting an edition.
- Copies keep what a note said before Cortex corrected it, and recovering one brings it back as history. The rehearsal checks it.
- When recovering, a note that was corrected after the copy is hidden, not erased as if it had been withdrawn. If it was withdrawn later, the withdrawal prevails.
- Savia is no longer public. Nothing here links to it: the built-in methods link to the same texts in the Open Capability Catalog, and the automatic tests stopped downloading Savia Vaults. Whoever has it checks it with `tests/probe_real.py --vaults`.

## 0.7.0 · 2026-12-29

**Savia2 no longer saves on its own.** It proposes, you see the exact text and you approve it, one fact per note. [How it works](docs/MEMORY.md#from-saying-it-to-saving-it) · [Coming from 0.6](docs/MEMORY.md#coming-from-06)

### Added

- The start and `./savia memory recall` say how many notes of each class there are and how many they leave out. The oldest and the newest of every class enter, also with more than fifty notes in Cortex.
- The start says how many proposals, refused notes and damaged notes wait for a decision, and does not repeat a lesson that lost its source.
- When Cortex cannot be read in full for a reason other than its size, the start says so with the code of the error.

### Changed

- `memory save`, `batch`, `correct` and `withdraw`, and the lessons of reviews and methods, leave a proposal with its exact text and digest, one for each note. `memory pending` lists them, `memory approve ID --digest DIGEST` applies them and `memory reject ID` deletes them. Notes that an earlier version left waiting become proposals.
- **You approve the exact text.** Savia2 asks with your client's question, up to four notes at a time: ✓ save, ✎ change or ✗ do not save. In Claude Code, two hooks check that the question showed the whole text and that you chose ✓; `memory approve` refuses without that yes, and each yes serves once. In other clients it works, and the note says `yes declared by the assistant`.
- Withdrawing the note of a tool turns the tool off: it is not run, not offered and cannot check a delivery. The script stays in the profile until you drop it. A silent memory, a note still waiting or a tool kept before this change leave it working, and `tool use` says so. A tool can be kept again after its note was withdrawn.
- A copy is now one `.zip` with the export of Cortex (over its limit, the database), the withdrawal ledger and its mark, and it counts only if the three match. Earlier copies are still recovered. `memory backup` says where the withdrawal key is, which no copy holds.
- Internal: memory is split by responsibility (`s2/recall.py`, `s2/copies.py`, `s2/demo.py`).

### Removed

- `--reconcile`. An approved operation with an unknown result recovers on its own.
- `./savia call memory` no longer writes.

### Fixed

- A busy memory is no longer told to restore, which loses what was saved after the copy. The advice follows the reason of the failure; when it is not known, Savia2 says so.
- Recovering no longer trusts the mark of the copy itself. It wants every withdrawal that the ledger, the receipts and the copies know of. If one is in no ledger it stops, changes nothing and names it; going on is an express option that names what may come back.
- A memory folder put back from an earlier day no longer makes a daily copy, nor pushes out the ones that remember later withdrawals. `start` says so.
- A cut while copying or recovering leaves the former base or the recovered one, whole, and does not lose the receipts of what was saved after the copy. New files are only for their owner, whatever the umask.
- An edition of Cortex that the copies cannot follow is not adopted.
- The last `tool keep` counts. Withdrawing the note of a tool, or correcting it by hand, also sets aside what still waits to say it again, even if it was cut halfway. The answer says where it is.

## 0.6.1 · 2026-12-28

- `how` and `cap search` take the person's own words in `--said`, beside the task in English. If the task arrives in another language, the answer asks to translate it first. It needs an edition of the catalogue from this date to recognise it.

## 0.6.0 · 2026-12-26

What depended on the model remembering an instruction is now decided by programs, without tokens. It comes from studying what was worth bringing from Savia; its methods were already in the catalogue.

### Added

- Long outputs of commands arrive reduced in Claude Code, and the same one is not read twice. [How it works](docs/TOOLS.md#read-less).
- Claude Code asks before pushing, merging, publishing or deleting, and refuses to force a push. [The rules](SECURITY.md#what-the-client-asks-you).
- `s2-executor` and `s2-reviewer` do not start without their task.

### Changed

- Four tools of Claude Code that Savia2 does not use are left out. Its first request is now smaller with Savia2 than without it.
- The instructions speak to anyone, whatever their job.

### Fixed

- The newest edition of the catalogue marks the methods that name a tool for their mechanical part, and Savia2 left them out of its searches without a word. **Update if you search the catalogue.** A mark it does not know no longer hides a result.

## 0.5.1 · 2026-12-26

### Added

- `tools/trial.py` measures with your own client whether Savia2 saves tokens and still answers well, up to the amount you set. [How to use it](docs/ECONOMY.md#measure-it-with-your-client).

### Changed

- The instructions no longer ask for `how` when one known command is enough. That turn sent the whole context again for nothing.

## 0.5.0 · 2026-12-26

### Added

- **Tools of the catalogue.** `how` offers them and `tool bring` keeps them, after checking that they give the exact output their author published. New ones arrive with each edition of the catalogue, without changing Savia2. [How it works](docs/TOOLS.md#bring-one-from-the-catalogue).
- `how` and `tool list` say when a tool of the catalogue has a newer edition, and `tool use` stops if it was withdrawn.

### Fixed

- `tool use NAME --write` and `--where` were not understood after the name, although the help asked for them there. Tools kept with `--changes` could not be used from the terminal.

## 0.4.0 · 2026-12-26

**Burning tokens is the last resort.** The AI orchestrates and deterministic tools solve. [How it works](docs/TOOLS.md).

### Added

- `how` finds the cheapest way to solve something, without a model: what is known, your tools, the tasks of the project, installed programs and, last, a method.
- `tool` keeps the scripts that worked. They are rehearsed, approved by you once, saved in memory and used from then on.
- `brief` reduces a long output to what matters and keeps the rest at hand.
- `task create --check c1=TOOL` lets a tool decide a criterion, without a reviewer.
- `economy` counts what was solved with tools and what was given to a model.

### Changed

- `task create` stops if a tool may already do the same. Go on with `--because`.
- The instructions of the client start from tools and leave methods and delegation for the end.
- Claude Code asks before keeping or recovering a tool and before using one that changes things, whatever else you have allowed.

## 0.3.2 · 2026-12-26

Found by attacking 0.3.1 with damaged files, hostile servers, planted code and random arguments. [What was tried](docs/VERIFICATION.md#attacks). Update if you use `component use --url` or a copy of the catalogue that others can write to.

### Security

- An address given to `component use --url` could be read by Git as an option and run a command. Only `https`, `ssh` and local files are accepted now.
- Compiled Python planted in a copy of the catalogue ran without being noticed. It is ignored now.
- The digest of an edition covers every file next to its code, subfolders included.
- Notes with invisible letters or marks that reverse the order of the text are refused, because they can hide instructions.

### Fixed

- A memory server that never stops talking, or never reads, blocked Savia2 for good. Every wait has an end now, shorter at the start of a session.
- Unexpected answers from a server, and private files with the wrong content, stopped the session. It always opens now, and says what is wrong.
- A note is kept even if the configuration is damaged. It reaches its project when that is repaired.
- A damaged task or waiting note no longer hides the rest.
- An update cut halfway could stop all later updates.
- Emoji made of several parts, such as 👩‍💻, were refused.
- A pipe inside the folder of a dome blocked every search.
- Cortex could not be copied if the path of the profile had `?`, `#` or `%`.

## 0.3.1 · 2026-12-26

Found by testing 0.3.0 in an isolated container, with made-up data. [What was tried](docs/VERIFICATION.md#rehearsal-in-a-container).

### Added

- A copy a day of the Cortex that Savia2 keeps, the last seven, and `memory restore` to recover one.

### Fixed

- A note could enter another project if its text began with that project's label.
- Recent notes hid decisions at the start of a session. Decisions, preferences and lessons go first now.
- `memory recall TEXT` mixed what matched with what did not. If nothing matches, it says so with `matched: false`.
- Over 4,096 notes, Cortex could not be backed up, and so it could not be updated either.
- A damaged private file stopped every command without saying which one. It is named, and the setup sets it aside.
- An altered method inside an adopted edition of the catalogue was served. It is refused now.
- When Cortex did not answer, the message did not say what to do.

## 0.3.0 · 2026-12-26

Savia2 now depends on what the catalogue and Cortex do, and no longer on their version. [The analysis](docs/EVOLUTION.md).

### Added

- **Editions.** New versions of the catalogue and Cortex are downloaded apart, rehearsed against a contract and adopted if they pass, with rollback. Daily, on request or never.
- **Tools.** `tools` and `call` reach any tool a component offers, even if it did not exist when this version was written.
- **Domes.** The memory can be a Savia Vaults server or a folder of Markdown, besides Cortex.
- **Persistence.** An outbox keeps every note until the memory confirms it. A session hook recovers the memory at every start and after compacting.
- **Learning.** Each review saves its outcome, and `cap show` returns it as `experience`.
- **Projects** with several repositories and, if needed, their own memory. `open` starts Claude Code with all of them.
- **Interactive questions** for every decision that belongs to the person.
- **Setup assistant**, in the terminal and inside the client. It resumes, and reopens if something breaks.

### Changed

- One private profile per person, instead of one per folder. That of 0.2 is recognised.
- A better edition of a method no longer blocks a task in progress, which keeps its own copy.
- `cortex connect` is now `memory add`, and `catalog …` is `component …`. `cortex` still works as another name for `memory`.
- Tasks created with 0.2 have to be created again.

### Fixed

- The pin of the catalogue's client covered two files of code. It covers all of them.

### Documentation

- README for people who do not know the project, [security notes](SECURITY.md) and [contribution guide](CONTRIBUTING.md).
- The licence names the author, and the [notice](NOTICE.md) says which part comes from where.

## 0.2.0 · 2026-12-26

### Added

- Connection to the [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog): `catalog connect`, `update`, `status` and `disconnect`; `cap search`, `cap map` and `cap show` over it. See [docs/CATALOG.md](docs/CATALOG.md).
- Mandates can use any method of the catalogue. They pin its digest and keep the exact text delivered. Long methods travel by reference, so the package stays under 6 KiB.
- `catalog update` lists the tasks whose method has changed.
- `cap retire` also applies to Capabilities of the catalogue.
- Continuous integration, with and without the real catalogue.

### Changed

- Everything is in English: commands, options, JSON fields, built-in Capabilities, agents and documentation. **Commands and private state of 0.1 are not compatible.** Memory is: see [Coming from 0.1](docs/MEMORY.md#coming-from-01).
- Reading several records starts the Cortex engine once instead of once per record.
- `cap search` returns an object with `results` and requires at least half of the words to match in local methods.

### Removed

- The index of 2,751 Savia resources and `origen` commands. The catalogue holds 98 % of them with identical content, and can load them.

## 0.1.0 · imported on 2026-12-26

First edition, in Spanish: local Cortex, six Capabilities, tasks with review and an index of Savia. It is the first commit of this repository.
