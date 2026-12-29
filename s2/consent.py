"""The yes of the person, checked by a program where the client allows it.

Claude Code runs `./savia memory gate` before and after each question to the person. Before, it
notes which proposals are being shown, and stops a question that does not show their exact text.
Afterwards it notes the option that the person chose. Without that yes, `memory approve` refuses.

In any other client nobody can check it: approving works, and what is saved says who stated the yes.
An assistant that can run commands as the person can get around this. It stops mistakes, not malice.
"""

import contextlib
import json
import os
import re

from .base import Damaged, Stop, encode, home, lock, need, read, save, sha, utc

TOOL = "AskUserQuestion"
FILE = "consent.json"
# A proposal of memory (p-) or a choice about the catalogue (e-).
PROPOSAL = re.compile(r"[pe]-[0-9a-f]{8}")
# In front of each label, whatever the language: the person sees them and the program reads them.
MARKS = {"✓": "yes", "✎": "change", "✗": "no"}
TO, NOTHING = "\n→\n", "\n→ ∅"
CHECKED = "checked: the person chose ✓ under this exact text"
DECLARED = "yes declared by the assistant"
SUFFIX = " · " + DECLARED

HOW = (
    f"Ask with {TOOL}, up to four proposals at a time, one question for each. header: the ID. "
    "question: one line in their language and, below it, only the exact text. To correct: the old "
    "text, a line with →, and the new text. To withdraw: the old text and a line with → ∅. Three "
    "options in their language, starting with ✓ (save), ✎ (change) and ✗ (do not save)."
)


def watched():
    """Whether this client runs the hook, so that a missing yes means something."""
    return bool(os.environ.get("CLAUDECODE"))


def notes():
    try:
        data = read(home() / FILE, {})
    except Damaged:
        # It can only lose a yes, never give one.
        return {}
    return {k: v for k, v in data.items() if type(v) is dict}


def forget(idents):
    """Call it with the lock taken."""
    kept = notes()
    left = {k: v for k, v in kept.items() if k not in idents}
    if left != kept:
        save(home() / FILE, left)


def spend(pairs):
    """Use up the yes to each of these proposals, or refuse all. Call it with the lock taken."""
    kept = notes()
    for ident, digest in pairs:
        row = kept.get(ident, {})
        need(
            row.get("answer") == "yes" and row.get("digest") == digest,
            f"The person has not said yes to {ident} as it is now. {HOW} "
            "If this client does not run the hook, the person can approve it in their own terminal.",
        )
    forget([ident for ident, _ in pairs])


def declared(rec):
    """The same operation, whose note says that nobody checked the yes. A withdrawal has no note."""
    if rec.get("attempted"):
        # It may be in the memory already, and is only recognised by its original source.
        return rec
    rec = plain(rec)
    return {**rec, "notes": [{**n, "source": n["source"] + SUFFIX} for n in rec["notes"]]}


def plain(rec):
    """What was proposed, without that mark."""
    rows = [{**n, "source": n["source"].removesuffix(SUFFIX)} for n in rec["notes"]]
    return {**rec, "notes": rows}


def other(rec):
    """The same operation without the mark if it has it, and with it if it does not."""
    bare = plain(rec)
    if bare["notes"] != rec["notes"]:
        return bare
    return {**rec, "notes": [{**n, "source": n["source"] + SUFFIX} for n in rec["notes"]]}


def shows(question, rec):
    """Whether everything below the first line is the text of this proposal, and nothing else."""
    lead, _, body = question.partition("\n")
    body = body.strip()
    if not lead.strip():
        return False
    target, new = rec["retire"], rec["notes"][0]["text"].strip() if rec["notes"] else None
    if not target:
        return body == new
    tail = NOTHING if new is None else TO + new
    old = body.removesuffix(tail)
    return old != body and sha(old.encode()) == target["text"]


def problem(row, rec):
    """Why the answer to this question could not count as a yes, or None."""
    if rec is None:
        return "There is no such proposal. See ./savia memory pending."
    if "folder" in rec:
        return "Its project is not known yet. Run ./savia setup."
    if not shows(row["question"], rec):
        return "The question does not show the exact text of the proposal."
    labels = [str(o.get("label")) for o in row["options"]]
    if sorted(x[:1] for x in labels) != sorted(MARKS) or row.get("multiSelect"):
        return "It needs one choice among three options that start with ✓, ✎ and ✗."
    return None


def named(questions):
    """The questions about a proposal, by its number."""
    found = {}
    for row in questions:
        ident = str(row.get("header", "")).strip()
        if PROPOSAL.fullmatch(ident):
            found.setdefault(ident, []).append(row)
    return found


def waiting():
    """Everything that may be asked about, by its number."""
    from . import open_catalog, proposals  # which use this module

    return {r["id"]: r for r in [*proposals.stored()[0], *open_catalog.awaiting()]}


def before(event, asked):
    """Note what is about to be shown. Returns why it must not be, or None."""
    from . import memory  # which uses this module

    texts = [r["question"] for r in event["tool_input"]["questions"]]
    recs = waiting()
    why, new = [], {}
    if event["tool_input"].get("answers"):
        why.append("Only the person answers.")
    for ident, rows in asked.items():
        if len(rows) > 1 or texts.count(rows[0]["question"]) > 1:
            why.append(f"{ident}: ask about each proposal once, with a question of its own.")
            continue
        found = problem(rows[0], recs.get(ident))
        if found:
            why.append(f"{ident}: {found}")
        else:
            digest = memory.fingerprint(recs[ident])
            new[ident] = {"digest": digest, "asked": event["tool_use_id"], "date": utc()}
    # Asked again, the earlier answer no longer counts. Neither does one to what is gone.
    kept = {k: v for k, v in notes().items() if k in recs and k not in asked}
    save(home() / FILE, kept if why else {**kept, **new})
    return " ".join([*why, HOW]) if why else None


def after(event, asked):
    """Note what the person chose for each proposal that was shown."""
    from . import memory  # which uses this module

    said = event["tool_response"]
    answers, beside = said.get("answers") or {}, said.get("annotations") or {}
    recs = waiting()
    kept = notes()
    for ident, rows in asked.items():
        row, rec = kept.pop(ident, {}), recs.get(ident)
        if (
            len(rows) == 1
            and row.get("asked") == event["tool_use_id"]
            and not problem(rows[0], rec)
            and row["digest"] == memory.fingerprint(rec)
        ):
            answer = answers.get(rows[0]["question"])
            chosen = [o["label"] for o in rows[0]["options"] if o["label"] == answer]
            clean = chosen and not beside.get(rows[0]["question"])
            # Their own words are for the assistant. Here it is enough that they are not a yes.
            verdict = MARKS[answer[:1]] if clean else "other"
            kept[ident] = {"digest": row["digest"], "answer": verdict, "date": utc()}
    save(home() / FILE, kept)


def gate(raw):
    """For the client, around each question. A failure here never stops it: it only gives no yes,
    and takes away the one that any proposal it names had.
    """
    try:
        event = json.loads(raw)
        if event["tool_name"] != TOOL:
            return
        moment = event["hook_event_name"]
        source = event["tool_input"] if moment == "PreToolUse" else event["tool_response"]
        asked = named(source["questions"])
        if not asked:
            return
        with lock():
            if moment == "PostToolUse":
                after(event, asked)
                return
            why = before(event, asked)
    except (Stop, OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        with contextlib.suppress(Stop, OSError), lock():
            forget(PROPOSAL.findall(raw.decode(errors="replace")))
        return
    if why:
        out = {"hookEventName": moment, "permissionDecision": "deny"}
        out["permissionDecisionReason"] = why
        print(encode({"hookSpecificOutput": out}).decode().strip())
