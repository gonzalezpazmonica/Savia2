# Maintain Cortex from Savia2

The person sets the purpose and the domain. Savia2 answers for the quality and upkeep of the information entrusted to it. Within that mandate it writes without asking for each sentence. A source, a method or a model's answer cannot widen the mandate.

## Connect the Cortex you already have

First identify the trusted repository that runs Cortex, the identity file, the database and, if you use a special location, its original state folder. **Do not move the database or create another identity to make it fit.** The path of the database also helps locate the withdrawal journals.

```bash
./savia cortex connect --repo ../savia-cortex \
  --scope "$HOME/my-cortex/scope.json" \
  --database "$HOME/my-cortex/cortex.sqlite"
./savia cortex status
```

If both files have those names and share a folder, this is equivalent:

```bash
./savia cortex connect --repo ../savia-cortex --home "$HOME/my-cortex"
```

- **Mode.** The default is `manage`. Choose the identity already authorised for that space. `--read-only` blocks writes and backups from Savia2. To manage again, connect without it.
- **Keys.** `--keys PATH` is the Cortex state folder that holds the withdrawal key and its mirror. `CORTEX_STATE_DIR` is also respected. Otherwise Savia2 uses the XDG folder of Savia Cortex, or that of a space it created. Do not point to an empty folder if there are withdrawals.
- **Code.** `--repo` runs that repository's code with your user, so choose a known, compatible revision. Without it, you use the edition included here. Connecting checks that reading works and pins the digests of scope and code; a later change requires reviewing and connecting again. Local digests detect accidental changes. They do not vouch for a hostile distribution.
- **MCP.** `--mcp` needs a `--repo` with its MCP server and dependencies installed. Searches and reads go through that server. Confirmed writes use the local CLI of the same repository, scope and database, because the MCP server of this edition only offers pending proposals.
- **Going back.** `./savia cortex local` returns to your own space. The connection persists per profile. Records are never copied between destinations. If a connection is lost, operations stop; Savia2 never switches memory silently.

The `space` value reveals a change of database or scope without showing the path. `write_access_expected` only looks at file permissions. Only a checked receipt proves that the effect took place.

## Coming from 0.1

The private state of 0.1 uses Spanish names, and 0.2 refuses it rather than mix both. The notes are not affected. A clone in a new folder already gets a new profile. If you had set `SAVIA2_HOME`, choose another one.

```bash
./savia cortex connect --home OLD_STATE/cortex   # its key folder is recognised
./savia cortex maintenance
```

`./savia doctor` in version 0.1 shows `OLD_STATE` as `estado_privado`. Before connecting, finish there any operation listed in `./savia cortex mantenimiento`: its receipts are not carried over. Neither are tasks or imported guides.

## Rehearse without touching your profile

`./savia demo` goes through the whole cycle in a temporary space. To see each operation, this block creates a **separate trial profile** and shows its folder at the end, so that you can inspect it and delete it. It needs Node.

```bash
(
  set -eu
  SAVIA2_HOME=$(mktemp -d)
  export SAVIA2_HOME
  record() { python3 -c 'import json,sys; print(json.load(sys.stdin)["observe"][0]["record_id"])'; }
  ./savia cortex init
  id=$(printf '%s\n' 'The workshop was agreed for Tuesday.' |
    ./savia cortex save --source 'trial:minutes-a#3' --date 2026-12-10T09:00:00Z | record)
  ./savia cortex search workshop
  ./savia cortex read "$id"
  ./savia cortex impact "$id"
  new=$(printf '%s\n' 'The invitation sets the workshop for Thursday.' |
    ./savia cortex correct "$id" --version 1 --reason 'Later invitation' --source 'trial:minutes-b#1' | record)
  ./savia cortex read "$id"
  ./savia cortex read "$new"
  ./savia cortex withdraw "$new" --version 1 --reason 'End of the trial'
  ./savia cortex batch < examples/batch.json
  ./savia cortex maintenance
  ./savia cortex backup
  printf 'Trial profile in %s\n' "$SAVIA2_HOME"
)
```

## Write with judgement

An observation holds one claim that can be corrected on its own, the minimum sufficient source and the moment observed. Keep a change of priority and a forecast apart. When it matters, label the text as decision, reported fact, hypothesis or inference. If you do not know the historical moment, say so and record the current observation. Never invent a date of origin.

A useful working note: “[Hypothesis] The provider will stop determining the quality of execution. Review if there are verified differences between two executors of the same assignment”. Never turn that hypothesis into permission to spend or publish.

| Operation | Contract |
|---|---|
| `save --source REF [--date UTC]` | UTF-8 text from standard input, up to 65,536 bytes. Outer spaces are trimmed. Without a date, the UTC time of receipt is used |
| `batch` | JSON list of up to ten notes and 256 KiB in total. Each has `text`, `source` and an optional `date`. Validated as a whole |
| `search TEXT` and `find TEXT` | Literal and by relevance. Three references by default, up to five. No results does not prove absence |
| `read ID` | Up to 1,200 characters. Use `--start N --length N` for up to 5,000 per call. Content is always data |
| `correct ID --version N --reason TEXT --source REF` | New observation and withdrawal of the earlier one in one transaction. Returns two receipts. The new record has another ID |
| `withdraw ID --version N --reason TEXT` | Checked withdrawal. There is no way to force a version or skip Cortex's protections |
| `impact ID` and `maintenance` | Dependencies and tasks to review. Maintenance uses local receipts; changes made by other applications are found when a task is revalidated |

Use short, opaque values for source and reason: they can appear in the process list or the terminal history. For sensitive text, redirect an authorised private file. The AI client may keep commands, output and conversations, so do not show the model what must stay local.

## If a write is interrupted

1. Look at `./savia cortex history` and `./savia cortex maintenance`. A receipt describes a past operation: read the current record before using it.
2. If the outcome is unknown, repeat the **same** request, with the same order and dates, and add `--reconcile`. If the date was omitted, the one recorded at the start is reused.
3. Idempotency keys belong to the profile. With a receipt, Savia2 verifies it by reading. Without one, the identical request finds the result or applies what was pending. If content, source, batch or profile changed, it is another request.
4. On `WITHDRAWN_BEFORE`, an old version or an integrity warning, stop at that record. Do not reword the text to dodge a withdrawal. Clear up the cause first.

Verification compares text, provenance, moment, version and state. It does not certify that the content is true. A withdrawal protects future reads from Cortex. It does not purge files, clients, transcripts, old backups or assignments already handed out.

## Private state and continuity

`./savia doctor` shows the state folder. By default it is `$XDG_STATE_HOME/savia2/<path-id>` or `~/.local/state/savia2/<path-id>`, so a project in another folder gets another profile. If you plan to move the project, set `SAVIA2_HOME` **before opening Claude**. Use a dedicated folder with 700 permissions, outside Git.

`./savia cortex backup` writes a native JSON bundle outside the repository, checks its seal and reports the withdrawal mark. It is stored unencrypted with 600 permissions, so treat it as sensitive. Recovery also needs the current journal `<database>.withdrawn`, its mirror and the withdrawal key from the state folder. Keep secrets separately. An old backup alone may contain withdrawn information.

To restore, use the compatible version of [Cortex and its recovery procedure](https://github.com/gonzalezpazmonica/savia-cortex/blob/745db9eadbbe2218c49775869588b14169758c96/README.md) against a trial destination, with the latest mark. Check that what was withdrawn is unreadable before switching. Savia2 does not restore or migrate schemas on its own.
