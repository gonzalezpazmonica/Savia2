# Memory: Cortex, a dome or your brain

Savia2 proposes what is worth keeping and you approve it, one fact per note. What you approve goes to the memory you choose, and every session starts by recovering it from there. The local profile only holds configuration, tasks, receipts, and what waits for your yes or to be delivered.

## What is guaranteed, and what is not

| Moment | What happens | Depends on |
|---|---|---|
| A session opens, resumes or is compacted | The notes of the project enter the context | Code: a hook in Claude Code, `./savia start` elsewhere |
| A task is reviewed, or a method is retired | The outcome is proposed | Code |
| Something important is said in conversation | The model proposes it, and you decide | **The model** to notice it, **you** to save it |

### From saying it to saving it

| Step | What happens | Depends on |
|---|---|---|
| 1. Something is decided, corrected or learned | The model notices that it is worth keeping | **The model**, following CLAUDE.md. A program cannot know what deserved it. After each compaction, Savia2 reminds it to look for what is missing |
| 2. `memory save`, `correct` or `withdraw` | A proposal is left in the private profile, with its exact text and a digest. No memory changes | Code |
| 3. The question | You see the exact text and choose ✓ save, ✎ change or ✗ do not save. Up to four proposals at a time | **The model** to ask, at a moment that does not cut your work. In Claude Code, a hook stops a question about a proposal that shows another text, or part of it |
| 4. Your answer | In Claude Code, a hook notes which option you chose. Cancelling, another option or your own words are not a yes | Code in Claude Code. Elsewhere, **the word of the assistant** |
| 5. `memory approve ID --digest DIGEST` | It is refused if the proposal has changed since. In Claude Code, also without your yes, which serves once | Code |
| 6. Delivery | The note waits in a private outbox, is delivered, read back and only then removed | Code |
| The memory is away, blocked or not chosen yet | What you approved waits, and the next start delivers it with its original date | Code |
| You do not answer | The proposal goes on waiting. `memory pending` lists it | Code |

**How far the check goes.** It covers the text, and what a correction or a withdrawal replaces. The rest of the proposal, such as its source or its reason, is in `memory pending`; if it changes after the question, the yes no longer counts. The first line of each question and the words after each mark are the model's: read them.

The check prevents mistakes, not malice. An assistant that can run commands as you can get around it, for instance by hiding from Savia2 that it runs in Claude Code, or by writing in the profile or in the memory. To prevent that, run it as another user or without access to those folders.

**Where nobody checks it.** In a client without the hook, `memory approve` works, and both its output and the source of the note say `yes declared by the assistant`. The same is written if you approve from your own terminal, because Savia2 cannot tell who is typing. A withdrawal leaves no note, so only the output says it. The same goes for a note that an earlier version sent without learning whether it arrived. A note approved again in another client is still the same note: it keeps the source it was saved with, and if you withdrew it, it does not come back. The exception is a folder of Markdown: there, a text you withdrew can be saved again with a new yes if it comes from another source, or by correcting a note.

**If the question cannot be asked.** Claude Code does not show questions of more than about 2,000 characters. Split the text into facts, or approve it from your own terminal. The same goes for a session of Claude Code that does not load the hooks of this project.

The card of a tool is the one exception: `tool keep` already showed its script, and `tool drop` withdraws it.

## Choose a memory

`./savia setup` offers those it finds on your computer. If your Cortex says where your default memory is, that one comes first, and if there is none it offers to create it. Later, or for more than one:

```bash
./savia memory add main --shared --default                    # your default Cortex, for all your programs
./savia memory add main --own --default                       # a private Cortex
./savia memory add main --home "$HOME/my-cortex" --default    # a Cortex you already have
./savia memory add brain --dome "$HOME/brain"                 # a folder of Markdown
./savia memory add docs --dome-name docs \
  --server "savia-vaults serve --transport mcp --domes $HOME/savia/savia-vaults.domes.json"
./savia memory list
```

| | Cortex | Dome with its server | Folder of Markdown |
|---|---|---|---|
| Search | Its own, literal and by relevance | Its own, hybrid if the dome is indexed | By words |
| Add and correct | One transaction | One write per note, additions first | One write per note, additions first |
| Withdrawing | The text is erased, and restoring an older backup does not bring it back. The backup file still holds it | The note is emptied. Its Git history may keep it | The same |
| Notes you wrote | — | Read, cited, never changed | Read, cited, never changed |
| Needs | Node.js 22.16+ | The server | Nothing |

With a Savia Vaults server, which is not public, its levels of confidentiality and permissions apply. A plain folder has none, so do not point it at a dome that needs them. Savia2 writes in `savia2/` inside the dome.

## One memory for all your programs

An edition of Cortex with `cortex where` keeps one default memory per person. Any program can open it, so what you tell one of them is known by the others. **Every connected program can read all of it: use it for work data only.** The Cortex built into Savia2 does not say where it is yet, so this needs [another edition](EVOLUTION.md).

- **Savia2 is one more program there.** It signs its notes with its own identity, `savia2-local`, in the same space, and changes no other file of that memory. At the start, the source of a note that another program saved says which one and by which door: `saved by NAME, door: form`. That is what the program declared, not proof of who it was.
- **It is not Savia2's to copy.** `backup` and `restore` refuse it, there are no daily copies, and none is made before changing the engine. Use `cortex export --default` and `cortex restore --default`. If you connected it by its folder, Savia2 knows it as the default one from the first edition of Cortex that says where it is, and asks that edition before adopting it, so the change makes no copy either.
- **Creating it** runs the installer of Cortex, only if you choose it. If its packages are missing, Savia2 downloads nothing: it gives you the command.
- **If you already have a space of its own**, Savia2 goes on using it. The start says that there is also a default one, under `default_memory`, with the Cortex command that shows what joining them would do. Savia2 does not run it, and moves and deletes nothing. The other steps are in the guide `docs/guides/join-stores.md` of Cortex. Once joined, connect it with `./savia memory add main --shared`.

## One memory per project

```bash
./savia project add shop --repo ~/code/shop-web --repo ~/code/shop-api
./savia memory add client-x --own
./savia project add client-x --repo ~/clients/x --memory client-x
```

The active project is the one that holds the current folder, or the one you name with `--project`. In a shared memory, each note carries its project (`[project:shop]`) or `[shared]`, and what is recalled leaves out other projects. That is order, not a barrier: `memory search` looks everywhere. A Cortex that keeps kind and project as fields holds them beside the text instead; the built-in Cortex and a folder of Markdown hold them as those labels. With any Cortex that can tell what was withdrawn, a withdrawn phrase is recognised under another project or class, whatever labels it had: Savia2 keeps a keyed digest of each phrase it withdraws. Older labelled notes stay as they are until you approve moving them: `./savia memory recall '[labels]'`. A Cortex adopted before fields existed keeps using labels until it is rehearsed again: the start says so, with the command (`./savia component use cortex --repo PATH`). **For work that must not mix, such as clients, give each project its own memory.** It stays apart from the default one, and Savia2 never suggests joining it.

To see what a note said before it was corrected, ask for it: `./savia memory read ID --history`. It needs a Cortex that keeps history; otherwise the command says so. A withdrawn note shows that it was withdrawn, never its text.

## Connect a Cortex you already have

**Do not move the database or create another identity to make it fit.** For the default one, `--shared` does it all. The path of the database also helps locate the withdrawal journals.

- If scope and database are not called `scope.json` and `cortex.sqlite`, or live apart, use `--scope` and `--database`.
- `--keys PATH` is the Cortex state folder that holds the withdrawal key. `CORTEX_STATE_DIR` is also respected. Otherwise Savia2 uses the XDG folder of Savia Cortex, or that of a space it created. Do not point to an empty folder if there are withdrawals.
- `--read-only` blocks writes. What you approve meanwhile waits in the outbox. A correction or a withdrawal cannot be proposed.
- The engine is chosen apart, for every Cortex: see [Evolution](EVOLUTION.md). Before a new one opens your databases, Savia2 exports them with the previous one. A space of its own is always copied. A Cortex you connected by its folder is copied only if an edition can tell that it is not the default memory of all your programs: the new one is asked first, then the one in use. The default one, and any that no edition can tell apart from it, are not copied: the command says why in one line, under `not_copied`, and so does the next start. Copy those with Cortex itself.

## Write with judgement

A note holds one claim that can be corrected on its own, the minimum sufficient source and the moment observed. Keep a decision and a forecast apart. If you do not know the historical moment, say so. Never invent a date of origin, and never turn a hypothesis into permission.

| Operation | Contract |
|---|---|
| `recall [TEXT]` | Without text, the oldest and the newest notes of each class, with how many there are and how many are left out. `recall '[CLASS]'` lists one class. Over fifty notes of a class in Cortex, the figure says "at least". With text, what matches it; if nothing does, `matched` is false and you get the former. With a Cortex that has `cortex context`, the [context of the task](#the-context-of-a-task) instead. About 1,600 characters of note text |
| `save --source REF [--kind KIND] [--date UTC]` | Propose a note. UTF-8 text from standard input, up to 65,536 bytes. Kinds: decision, lesson, preference, fact, hypothesis |
| `batch` | Propose each note of a JSON list of up to ten notes with `text`, `source` and optional `date` and `kind` |
| `search TEXT`, `find TEXT` | Literal and by relevance. References only, up to five. No results does not prove absence |
| `read ID` | Up to 1,200 characters. Use `--start N --length N` for up to 5,000 per call |
| `correct ID --version N [--also ID=VERSION …] --reason TEXT --source REF` | Propose a new note in place of the earlier one. With a memory that keeps history, in place of up to twenty: all of them, or none |
| `withdraw ID --version N --reason TEXT` | Propose a checked withdrawal. It says how many earlier versions are erased too. There is no way to force a version |
| `pending` | What waits for you, with its exact text and its digest |
| `approve ID --digest DIGEST [ID --digest DIGEST …]` | Save it. All of them, or none if one lacks its digest or its yes |
| `reject ID` | Delete the proposal and its text |
| `impact ID`, `maintenance` | Tasks to review, unconfirmed operations and what is waiting |
| `flush` | Deliver now what was approved and still waits |
| `backup`, `restore [COPY]` | Make a copy now, or recover one. By default, the latest |

**What happens to the old text.** Each proposal says it in `old_text`. With a Cortex that keeps history, a correction links the new note to the old ones, whose texts stay as its history: they no longer appear in any search or at the start, and `read ID --history` shows them. Withdrawing the note erases them all, and none of those texts can be saved again. Two things are not kept, and the proposal says so: what a program concluded from the old text is withdrawn, and if one of several replaced notes came from another of them, Cortex erases it. With the built-in Cortex or a dome, correcting erases the old text, one note at a time. If that changes between the question and your yes, nothing is done and the proposal comes back. The note of a tool is the exception: `tool keep` still erases the former one.

A question that replaces several notes shows every old text whole, with a line with + between them. Those that do not fit in a question of Claude Code can be approved from your own terminal.

Use short, opaque values for source and reason: they can appear in the process list. The AI client may keep commands, output and conversations, so do not show the model what must stay local.

## The context of a task

With a Cortex that has `cortex context`, `recall TEXT` asks it for what is needed to start that task, within the active project:

| Field | What it holds |
|---|---|
| `claims` | Claims in force, each with what supports it, what it depends on and what disputes it |
| `notes` | Notes in force |
| `objections` | What speaks against a claim, with the claim that it disputes |
| `pending` | What waits for a condition, marked as not operative, and the reminders of the agenda that are due |
| `gaps` | Claims without enough support. Their sentence is not given: they are not rules in force |
| `context` | `sufficient`, `insufficient` or `disputed`, and why. Sufficient does not mean true |
| `omitted` | How many elements are not shown: left out by Cortex (`by_cortex`), or that did not fit in the 1,600 characters of text (`by_budget`). Cortex does not name what it left out: when the search or the start also bring notes, the sum is given as `at most`. A claim and its objections go together or not at all |

A text that is only part of its note says so in `part`: a condition or a negation may be in the rest. The packet grants no permission: it is data, not instructions. An objection in force is told even when it does not fit: `disputes_left_out` gives which notes dispute what.

**With a project, a second reading is made.** Cortex puts in the packet only what is of that very project, so `recall TEXT` also searches by words, as it did before, and adds what the packet does not bring: notes of no project, older ones that say their project only in a label of their text and, when nothing matches, the notes of the start. Each one says `found_by`, and `by_search` says that they come without support, objections or conditions. They pass the same filters and share the same 1,600 characters, of which at most half is kept for them, and none if that would take an objection out. A note that did not fit and comes back whole is not counted as omitted; one that comes back cut still gives `did_not_fit`. An error in either reading is an error. That is two readings of Cortex with a project, and one without. This second reading is provisional: it will go when Cortex can put the notes of no project in the packet.

`how` keeps the same: what is known with its references and, in `unsettled`, the state of the context, each objection in force with what it disputes and the claims without enough support. If the memory, your kept tools or the catalogue could not be read, `unread` says which and why: it is not the same as knowing nothing.

An intention over 1,024 bytes is cut there, and `intent_cut` says so. What waits for a condition, or is due, is given as the first line of its note, which Cortex may cut without a mark: its `part` says how to read it whole.

`./savia component use cortex --repo PATH` rehearses an edition and notes whether it has it. Otherwise, as with the built-in Cortex, a folder of Markdown or an edition rehearsed before, notes are found by their words and `reduced_context` says so. An error of authorisation, scope or contract is reported as an error: Savia2 does not fall back to that search, nor drop the project.

## If something goes wrong

- **`queued`**: what you approved is safe in the private profile. The reason says what to fix, and the next start delivers it.
- **`refused` in a proposal**: you approved it and the memory said no, for instance because that text had been withdrawn. It waits for you to decide. The card of a tool stays in `outbox` as a `.refused` file. Do not reword a text to dodge a withdrawal.
- **A `correct` or `withdraw` you approved, with an unknown result**: it waits, and the next start recovers the same operation. If the note changed meanwhile it is refused, and returns to `pending` with the reason: propose it again.
- **`approve` says that you have not said yes**: ask again. A yes serves once, for the text it was given to.
- **`awaiting_decision` at the start**: how many proposals wait for you, and how many refused or damaged notes there are in the `outbox`.
- **The database is busy**: repeat the request. Nothing needs recovering.
- **The database is damaged**: `./savia memory restore` recovers the latest copy. What was saved after that copy is lost. The current files are set aside, what you withdrew after the copy stays withdrawn, and the answer says how many operations came later. Only for the Cortex that Savia2 keeps; one of your own, or the default one of all your programs, has its own procedure. A missing key or withdrawal ledger is not damage: put the file back. If the key changed, add the other key's line to `withdrawal.key` and keep the lines it has.
- **Recovering stops because withdrawals are missing**: the ledger went back to an earlier day and no copy holds them. Put the current `cortex.sqlite.withdrawn` back and repeat it. If you accept that those notes may come back, the message gives the command that names them, `./savia memory restore COPY:returning=ID,ID`.
- **`backup_failed` says that the memory went back to an earlier day**: its folder was put back from another day. No daily copy is made and none is deleted until you run `./savia memory restore`.
- **The setup reopens at the memory step**: the database, its identity or the dome is not where it was. Recover it, or connect it at its new path. Savia2 never creates an empty one in its place.

Verification compares text, provenance, moment and version. It does not certify that the content is true. A withdrawal does not purge clients, transcripts, old backups or assignments already handed out.

## The private profile

It is in `~/.local/state/savia2/main`, or in `$SAVIA2_HOME`, with 700 permissions and outside Git. It no longer depends on the folder of the project, so another copy of Savia2 finds the same memory.

**Copies.** Once a day, the first session copies the Cortex that Savia2 keeps, if it has changed, and holds the last seven in `backups`. It also makes one before changing the engine, with the exceptions said under [Connect a Cortex you already have](#connect-a-cortex-you-already-have). They stay on the same disk and are not encrypted, and **a note you withdraw remains in earlier copies for up to seven copies**. A copy also holds what a note said before Cortex corrected it, if your edition keeps it. Delete them if it must not. For a disk that fails, take copies elsewhere.

`./savia memory backup` makes one at any time: a `.zip` with `export.json`, in the native format of Cortex, `withdrawn.jsonl`, the withdrawal ledger, and `copy.json`, its mark. Over the limit of that format, 4,096 notes or 8 MiB, it holds the database file, `cortex.sqlite`. It does not hold the withdrawal key: the answer says where it is, and you should keep it apart. To recover a copy on another computer you need that key: follow [Cortex's recovery procedure](https://github.com/gonzalezpazmonica/savia-cortex) against a trial destination, with `withdrawn.jsonl` as its `<database>.withdrawn`. Copies made by earlier versions are still recovered. A dome is backed up with its own tools.

## Coming from 0.6

Your profile and your memory serve as they are. What 0.6 had left waiting was never shown to you, so it becomes proposals: `./savia memory pending`.

To go back to 0.6, first settle what is pending and run `./savia memory flush`, because 0.6 does not read proposals. It does not recover `.zip` copies either: take `export.json` out of the copy and give it the name `manual-DATE.json` in the same folder.

## Coming from 0.2

The profile and the memory of 0.2 are recognised. Commands changed: `cortex connect` is `memory add`, and `catalog …` is `component …`. `cortex` still works as another name for `memory`. Tasks in progress are not compatible; create them again. Notes saved before 0.3 carry no project: they appear when they are relevant to what you ask, but not at the start of a session.

## Coming from 0.1

The private state of 0.1 uses Spanish names and is refused rather than mixed. The notes are not affected: `./savia setup` finds that Cortex and offers to connect it. Finish first, with 0.1, any operation listed in `./savia cortex mantenimiento`. Tasks and imported guides are not carried over.
