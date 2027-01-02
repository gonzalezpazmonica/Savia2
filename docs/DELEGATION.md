# Delegate without losing judgement

Savia2 answers for the whole assignment. It decides when a query is enough, when to run a local function and when a clean context is worth opening. If a calculation is already proven, repeating it with another model adds cost and little evidence.

Delegating to a model is [the last step](TOOLS.md). `task create` stops if a tool of yours or a task of the project may do the same, unless you say why with `--because`. In Claude Code, `s2-executor` and `s2-reviewer` do not start without a task in the right state. A criterion that a program can decide takes `--check c1=TOOL`, and then no reviewer has to look at it.

## What travels

A mandate holds goal, verifiable criteria, method, allowed inputs, deadline, effect and budget. Memory content stays out: only identifiers travel, and their digests stay in the private task. If a person authorises showing information to a receiver, give the minimum view. Check local paths before transferring anything.

The method can be [local](../catalog/README.md) or from the [open catalogue](CATALOG.md). When the mandate is created, Savia2 pins its digest and keeps a private copy. If the package would exceed 6,144 bytes, the method travels as a path to that copy, and your client may ask for permission to read it.

The CLI issues the assignment. Claude Code can pass it with Agent to `s2-executor`, whose only declared tool is Read. To review, `s2-reviewer` receives the result, the criteria and the necessary sources, without the producer's reasoning. The client may add project instructions to its context. Do not assume isolation at the level of the operating system.

A mandate here allows a draft or a proposed patch. It gives no permission to apply it, deploy or change a policy, even if the method describes those steps. To edit code, use an executor with write tools only when that effect was requested, and in a bounded working copy. Test changes to Cortex with a synthetic database, away from the engine that manages active memory.

## The criteria that decided the choice

Reading a note and creating a mandate are two commands. Savia2 joins them. `how`, `memory recall` and `memory read` note which preferences and decisions they showed: their identifiers, never their text. A reading counts for 24 hours and its row is removed at the first reading after that. Without a context packet, `how` shows three notes at most, criteria first: only those count as read. The note of a variant or of a kept tool is never a criterion, also when given with `--source`. With [the context of a task](MEMORY.md#the-context-of-a-task), the notes, objections and waiting notes that `how` or `recall` show count as read, and so do the notes behind each claim they state; the packet does not say their class, so it is asked when the task is made, and if one of them was withdrawn meanwhile, `task create` says that a note read before, which may be a criterion, has changed. The next `task create` of that project and memory shows them and creates nothing yet (`created: false`, exit code 3):

```bash
./savia memory recall 'lamp'
./savia task create meeting-agreements 'Choose a lamp' --criterion 'One offer'
# would_bind: [{ref: "r1a2b3c4", class: "preference", version: 1, applies_to: "all", text: …}]
./savia task create meeting-agreements 'Choose a lamp' --criterion 'One offer' --decided-by r1a2b3c4
```

Give `--decided-by` once for each one that decided the choice, or `--decided-by none` if none did. Only those are bound, with identifier, version and scope. Facts are never bound. A preference or decision given with `--source` is bound too, read before or not. Being bound grants nothing: it does not widen the effect of the mandate.

When a bound criterion is corrected or withdrawn, the task can no longer be assigned, delivered or reviewed. `task show` then gives only its state, its files and its references, without goal, criteria or proofs, and asks what matters to the person now. The same holds for the review lessons of that task when the note is withdrawn. If a criterion changed between reading it and creating, `task create` says so (`changed_since_read`) until you read the memory again. The facts stay readable, and a new task with `--decided-by none` compares them alone.

### Three references at most

A mandate carries three references at most, `--source` and bound criteria together. Savia2 fills them in this order: first what you gave with `--source`, then the criteria in the order of your `--decided-by`. Name first the ones that weigh most.

If more criteria decided the choice, the rest stay unbound and the task is not fully bound:

- Before creating anything, `left_unbound` counts and names those that would stay out if all of them decided, named as listed.
- The answer of `task create` and `task show` give `bound_in_full: false` and, under `unbound`, how many there are and their identifiers.
- Correcting or withdrawing one of them does not stop the task: it can still be assigned, delivered and reviewed, and it may still say what that criterion said. Check it yourself. A review lesson of the task is not quoted once one of them is withdrawn: not when `task review` or a check proposes it, not in `memory pending`, `recall` or `read`, and an approval with a digest seen before is refused. `memory impact` and `memory maintenance` name the tasks that left it unbound (`unbound_in`, `review_unbound`).

Holding more of them through one reference would need Cortex to resolve a set of notes. Its contract cannot today.

What this does not cover:

- The notes shown at the start of a session do not count as a reading. Read them with `memory recall`, or give `--source`.
- A task made without reading the memory behaves as before.
- `--decided-by none` is the word of whoever creates the task. Savia2 does not read the delivery to contradict it.
- What is read through `call memory` is not noted.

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

## Whom the result affects

A criterion can be met by a result that does not work for someone who bears it: two shifts are covered, and one of them cannot be worked by the person it was given to. Name those people when the task is created, with opaque identifiers, not with their names:

```bash
./savia task create meeting-agreements 'Propose a new split of two shifts' \
  --criterion 'Cover both shifts' --affects p-a --affects p-b
```

A constraint is a note like any other, proposed and approved as always. It begins with `[constraint:ID]` and then says what it prevents, in operational terms:

```bash
printf '%s' '[constraint:p-b] Not available the afternoon of 2027-01-08' |
  ./savia memory save --kind fact --source rota
```

Do not write why, and do not ask. The reason is not part of the constraint. A note that mentions the mark and does not begin with it (after its labels) holds no task: the proposal says so before you approve it.

While one of the people named has a current constraint, `task review` does not answer `reviewed`. It answers `unresolved_constraint`, with `viable` false and the reference of each constraint. The evidence is kept and `criteria_met` is reported apart: meeting the criteria and being viable are two things. `task show` says the same, also of a task reviewed before the constraint was saved. A refuted delivery stays refuted and carries the signal too.

What else tells of the task says it as well. The lesson of its review, read by `memory recall`, `how`, `start`, `cap show` or `memory read`, or still waiting in `memory pending`, also inside the context of a task, carries `unresolved_constraint` with the reference and never the text, or `constraints_not_checked` if they cannot be asked. It is asked each time and only for tasks kept on this computer. `start` and `task open` list a held task as `unresolved_constraint`, and `memory impact` gives it as its last state.

- The text of the constraint and whom it is about are shown only where `memory recall` would show the note: the memory of the task in use, and a note of the active project or shared. Elsewhere only the reference appears.
- When it no longer holds, [withdraw or correct the note](MEMORY.md). Then review the same delivery again. If your tools decide every criterion, deliver the file again.
- Only the people named with `--affects` count. Nobody is deduced from the goal, the delivery or a note. Only notes of the task's project and shared ones apply.
- The signal gives and removes no permission: a review never authorises publishing. It does not stop you from looking for another solution: refute with `--failure`, also when your tools decided every criterion, or create another task.
- If the memory cannot be read, a task that names people is neither passed nor refuted.
- If there are more constraint notes than one search reaches, the memory is read in full. Where it cannot be, and none of a person named is found, nothing is passed.

One task can use all of it: a [variant](ORGANIC.md#variants-a-lasting-change-you-approve), the criteria that decided the choice, direct sources and the people it affects. Each is checked on its own. A task whose bound criterion changed shows no free text, and `task show` still gives the constraints of those it names. A variant and what it rests on do not count towards the three references.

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
