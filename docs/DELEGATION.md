# Delegate without losing judgement

Savia2 answers for the whole assignment. It decides when a query is enough, when to run a local function and when a clean context is worth opening. If a calculation is already proven, repeating it with another model adds cost and little evidence.

Delegating to a model is [the last step](TOOLS.md). `task create` stops if a tool of yours or a task of the project may do the same, unless you say why with `--because`. In Claude Code, `s2-executor` and `s2-reviewer` do not start without a task in the right state. A criterion that a program can decide takes `--check c1=TOOL`, and then no reviewer has to look at it.

## What travels

A mandate holds goal, verifiable criteria, method, allowed inputs, deadline, effect and budget. Memory content stays out: only identifiers travel, and their digests stay in the private task. If a person authorises showing information to a receiver, give the minimum view. Check local paths before transferring anything.

The method can be [local](../catalog/README.md) or from the [open catalogue](CATALOG.md). When the mandate is created, Savia2 pins its digest and keeps a private copy. If the package would exceed 6,144 bytes, the method travels as a path to that copy, and your client may ask for permission to read it.

The CLI issues the assignment. Claude Code can pass it with Agent to `s2-executor`, whose only declared tool is Read. To review, `s2-reviewer` receives the result, the criteria and the necessary sources, without the producer's reasoning. The client may add project instructions to its context. Do not assume isolation at the level of the operating system.

A mandate here allows a draft or a proposed patch. It gives no permission to apply it, deploy or change a policy, even if the method describes those steps. To edit code, use an executor with write tools only when that effect was requested, and in a bounded working copy. Test changes to Cortex with a synthetic database, away from the engine that manages active memory.

## Full rehearsal without a model

A fixed answer plays both roles. It shows what is recorded and proves nothing about an executor's quality. It uses a temporary profile.

```bash
(
  set -eu
  SAVIA2_HOME=$(mktemp -d)
  export SAVIA2_HOME
  field() { python3 -c 'import json,sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
  id=$(./savia task create meeting-agreements 'Identify the agreement and separate it from the proposal' \
    --criterion 'Attribute explicit agreements only' \
    --criterion 'Keep what is tentative as a proposal' \
    --input catalog/meeting-agreements/example.json --minutes 30 --attempts 2 | field id)
  ./savia task delegate "$id" --to demo-producer
  printf '%s\n' 'T2. Agreed to review on Thursday.' 'T1. Publishing on Friday is still open.' > "$SAVIA2_HOME/minutes.md"
  digest=$(./savia task deliver "$id" "$SAVIA2_HOME/minutes.md" | field sha256)
  ./savia task review "$id" --sha "$digest" --by demo-reviewer \
    --proof 'c1=Line 1 matches the wording of the agreement in T2.' \
    --proof 'c2=Line 2 keeps T1 tentative.'
  ./savia task show "$id"
  printf 'Trial task in %s\n' "$SAVIA2_HOME"
)
```

Each review proposes its outcome for the memory of the task's project. Once you approve it, the next choice of method starts from it.

In a real assignment, use a real delivery and a person, test or reviewer able to refute it. `--source ID` checks an active reference in memory. You can give up to three files and three references. Goals and proofs are stored as written, so keep sensitive information out of them.

## When to continue and when to stop

| Signal | Decision |
|---|---|
| The method adds little | `task delegate ID --free` leaves the guide out and keeps the assignment and its checks |
| The session is lost | `task open`, `task show ID` and `task package ID` resume an assignment without spending another attempt |
| There is a concrete failure | `task review ID --sha H --by checker-2 --proof 'c1=…' --failure '…'` |
| There is budget left | `task delegate ID --change '…'` allows one directed correction, if two attempts were agreed |
| Data or sources change, or the method is withdrawn or retired | The mandate is blocked. Review its grounds and agree a new one if it is still needed |
| `newer_method` appears | The task goes on with the text it was given. Create another one if the improvement matters |
| The assignment is withdrawn | `task cancel ID --reason '…'`. Also stop the client or process still working on it |
| There is no way to check it | Say what remains undetermined. Do not mark the result as verified |

The deadline is 90 minutes by default and 24 hours at most. One assignment is issued by default; a second needs an agreed budget and a reason. `task show` on a cancelled, expired or invalidated task returns JSON and exit code 3. A refusal or wrong input returns 2.

**Reviewed** means that someone declared evidence tied to the SHA-256 of that file under that mandate. Local review requires different names, which does not prove independence between people, organisations or providers. For significant effects, require external verification with real authority over the destination.
