# Memory: Cortex, a dome or your brain

Everything Savia2 learns goes to the memory you choose, and every session starts by recovering it from there. The local profile only holds configuration, tasks, receipts and what is still waiting to be delivered.

## What is guaranteed, and what is not

| Moment | What happens | Depends on |
|---|---|---|
| A session opens, resumes or is compacted | The notes of the project enter the context | Code: a hook in Claude Code, `./savia start` elsewhere |
| `memory save` | The note is written to a private outbox, delivered, read back and only then removed from the outbox | Code |
| The memory is away, blocked or not chosen yet | The note waits, and the next start delivers it with its original date | Code |
| A task is reviewed, or a method is retired | The outcome is saved | Code |
| Something important is said in conversation | The model decides to save it | **The model**, following CLAUDE.md |

The last row has no mechanical guarantee: a program cannot know what deserved to be kept. After each compaction, Savia2 reminds the model to save what is missing.

## Choose a memory

`./savia setup` offers those it finds on your computer. Later, or for more than one:

```bash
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

With a [Savia Vaults](https://github.com/gonzalezpazmonica/savia/tree/main/projects/savia-vaults) server, its levels of confidentiality and permissions apply. A plain folder has none, so do not point it at a dome that needs them. Savia2 writes in `savia2/` inside the dome.

## One memory per project

```bash
./savia project add shop --repo ~/code/shop-web --repo ~/code/shop-api
./savia memory add client-x --own
./savia project add client-x --repo ~/clients/x --memory client-x
```

The active project is the one that holds the current folder, or the one you name with `--project`. In a shared memory, each note carries its project (`[project:shop]`) or `[shared]`, and what is recalled leaves out other projects. That is order, not a barrier: `memory search` looks everywhere. **For work that must not mix, such as clients, give each project its own memory.**

## Connect a Cortex you already have

**Do not move the database or create another identity to make it fit.** The path of the database also helps locate the withdrawal journals.

- If scope and database are not called `scope.json` and `cortex.sqlite`, or live apart, use `--scope` and `--database`.
- `--keys PATH` is the Cortex state folder that holds the withdrawal key. `CORTEX_STATE_DIR` is also respected. Otherwise Savia2 uses the XDG folder of Savia Cortex, or that of a space it created. Do not point to an empty folder if there are withdrawals.
- `--read-only` blocks writes. What you save meanwhile waits in the outbox.
- The engine is chosen apart, for every Cortex: see [Evolution](EVOLUTION.md). Before a new one opens your databases, Savia2 exports them with the previous one.

## Write with judgement

A note holds one claim that can be corrected on its own, the minimum sufficient source and the moment observed. Keep a decision and a forecast apart. If you do not know the historical moment, say so. Never invent a date of origin, and never turn a hypothesis into permission.

| Operation | Contract |
|---|---|
| `recall [TEXT]` | Without text, the decisions, preferences and lessons of the project, and its latest notes. With text, what matches it; if nothing does, `matched` is false and you get the former. About 1,600 characters |
| `save --source REF [--kind KIND] [--date UTC]` | UTF-8 text from standard input, up to 65,536 bytes. Kinds: decision, lesson, preference, fact, hypothesis |
| `batch` | JSON list of up to ten notes with `text`, `source` and optional `date` and `kind` |
| `search TEXT`, `find TEXT` | Literal and by relevance. References only, up to five. No results does not prove absence |
| `read ID` | Up to 1,200 characters. Use `--start N --length N` for up to 5,000 per call |
| `correct ID --version N --reason TEXT --source REF` | A new note and the withdrawal of the earlier one |
| `withdraw ID --version N --reason TEXT` | Checked withdrawal. There is no way to force a version |
| `impact ID`, `maintenance` | Tasks to review, unconfirmed operations and what is waiting |
| `flush` | Deliver now what is waiting |
| `backup`, `restore [COPY]` | Make a copy now, or recover one. By default, the latest |

Use short, opaque values for source and reason: they can appear in the process list. The AI client may keep commands, output and conversations, so do not show the model what must stay local.

## If something goes wrong

- **`queued`**: the note is safe in the private profile. The reason says what to fix, and the next start delivers it.
- **A `.refused` file in `outbox`**: the memory said no, for instance because that text had been withdrawn. It is kept for you to decide. Do not reword a text to dodge a withdrawal.
- **`correct` or `withdraw` with an unknown result**: repeat the **same** request, with `--reconcile`.
- **The database is damaged**: `./savia memory restore` recovers the latest copy. The current files are set aside, what you withdrew after the copy stays withdrawn, and the answer says how many operations came later. Only for the Cortex that Savia2 keeps; one of your own has its own procedure.
- **The setup reopens at the memory step**: the database, its identity or the dome is not where it was. Recover it, or connect it at its new path. Savia2 never creates an empty one in its place.

Verification compares text, provenance, moment and version. It does not certify that the content is true. A withdrawal does not purge clients, transcripts, old backups or assignments already handed out.

## The private profile

It is in `~/.local/state/savia2/main`, or in `$SAVIA2_HOME`, with 700 permissions and outside Git. It no longer depends on the folder of the project, so another copy of Savia2 finds the same memory.

**Copies.** Once a day, the first session copies the Cortex that Savia2 keeps, if it has changed, and holds the last seven in `backups`. It also makes one before changing the engine. They stay on the same disk and are not encrypted, and **a note you withdraw remains in earlier copies for up to seven copies**. Delete them if it must not. For a disk that fails, take copies elsewhere.

`./savia memory backup` makes one at any time, in the native format of Cortex and with its seal checked. Over the limit of that format, 4,096 notes or 8 MiB, it copies the database file. To recover it on another computer you also need the current journal `<database>.withdrawn`, its mirror and the withdrawal key: follow [Cortex's recovery procedure](https://github.com/gonzalezpazmonica/savia-cortex) against a trial destination. A dome is backed up with its own tools.

## Coming from 0.2

The profile and the memory of 0.2 are recognised. Commands changed: `cortex connect` is `memory add`, and `catalog …` is `component …`. `cortex` still works as another name for `memory`. Tasks in progress are not compatible; create them again. Notes saved before 0.3 carry no project: they appear when they are relevant to what you ask, but not at the start of a session.

## Coming from 0.1

The private state of 0.1 uses Spanish names and is refused rather than mixed. The notes are not affected: `./savia setup` finds that Cortex and offers to connect it. Finish first, with 0.1, any operation listed in `./savia cortex mantenimiento`. Tasks and imported guides are not carried over.
