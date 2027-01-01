"""Variants: an approved note that says which kept tool serves a task in one declared scope, at which
exact edition, with which settings, on what evidence and what would make it wrong.

It is proposed and approved like any other note, and lives in the memory. The tool is generic: what
belongs to a scope travels in the settings. A search only finds a variant. Before it is used it is
read by its identifier, and its scope and the digest of its tool are compared with the task's.
A note retired here does not count, whatever the memory still says: see retired().

Two private files help and can never enable one: the identifiers seen, to say what became of them,
and the combinations that failed, so that they are not tried again. Neither holds data of a task.

What a card says stays in its note. A mandate records HELD and reads the rest again when it needs it,
so that nothing of a retired variant is left in it. A lesson names the evidence: see scrub().
"""

import contextlib
import json
import re
import shlex
import subprocess

from . import brains, brief, consent, kept, memory, projects, proposals, recall
from . import transport as ct
from .base import Damaged, Stop, encode, home, line, lock, name, need, read, save, sha, utc, visible

SEEN = "variants/seen.json"
REFUSED = "variants/refused.json"
# The exit code of a tool that cannot decide one input: it says nothing against the variant.
UNDECIDED = 3
# The most one search returns.
WINDOW = 50
# All that a mandate records of its variant: identifiers and digests, no word of its card.
HELD = ("id", "version", "key", "sources")
EVIDENCED = ", evidence: "
VALUE = re.compile(r"[A-Za-z0-9._+-]{1,60}")
EVIDENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/#-]{0,119}")
HEAD = re.compile(r"\[variant:([a-z0-9-]+)((?: [a-z0-9-]+=[A-Za-z0-9._+-]+)+)\] ")
CARD = ("task", "scope", "tool", "digest", "settings", "evidence", "invalid_if", "source_note")


def task_name(intent):
    """The name of a task: `sort parts` and `sort-parts` are the same one."""
    return name("-".join(re.findall(r"[a-z0-9]+", line(intent, 100).lower())))


def pairs(given, what="scope"):
    """{key: value} of KEY=VALUE arguments. A value of the settings is kept as written."""
    out = {}
    for item in given:
        key, sep, value = item.partition("=")
        need(sep and name(key) not in out, f"Give each {what} once, as KEY=VALUE.")
        out[key] = value
    return out


def declared(scope):
    need(
        type(scope) is dict and scope and all(VALUE.fullmatch(v) for v in scope.values()),
        "Declare the scope as KEY=VALUE, with letters, digits, dots, hyphens or underscores.",
    )
    for key in scope:
        name(key)
    return scope


def written(scope):
    return " ".join(f"{k}={scope[k]}" for k in sorted(scope))


def parse(text):
    """The card of a variant note, or None if the text is not one."""
    body = recall.bare(text)
    head = HEAD.match(body)
    if not head:
        return None
    with contextlib.suppress(ValueError, IndexError, KeyError, TypeError, AttributeError, Stop):
        card = json.loads(body.split("\n", 1)[1])
        whole = (
            set(card) == set(CARD)
            and card["task"] == head[1]
            and written(declared(card["scope"])) == head[2].strip()
            and all(type(v) is str for v in card["settings"].values())
            and all(type(e) is str and EVIDENCE.fullmatch(e) for e in card["evidence"])
            and type(card["tool"]) is str
            and type(card["digest"]) is str
            and type(card["source_note"]) in (str, type(None))
        )
        return card if whole else None
    return None


def live(cfg, idents):
    """{identifier: record now, or None if the memory no longer has it}. A warning stops it all."""
    try:
        rows, warned = ct.records(cfg, idents)
    except kept.SILENT as e:
        if not ("NOT_FOUND" in str(e) or "no such note" in str(e)):
            raise
        if len(idents) == 1:
            return {idents[0]: None}
        return {k: v for i in idents for k, v in live(cfg, [i]).items()}
    need(not warned, "The memory answered with warnings.")
    return {i: r if r["text"] is not None else None for i, r in zip(idents, rows)}


def propose(
    task, scope, tool, settings, evidence, invalid_if, source, from_note=None, shared=False
):
    """A proposal like any other. Nothing uses it until the person approves that exact text."""
    project = None if shared else projects.active()
    rec = kept.get(tool, project)
    need(not rec["changes"], "A variant cannot use a tool that changes things.")
    need(
        evidence and all(EVIDENCE.fullmatch(e) for e in evidence),
        "Give at least one opaque reference to evidence, without spaces.",
    )
    for key, value in settings.items():
        name(key)
        need(len(value) <= 100 and visible(value) and "\n" not in value, "A setting is too long.")
    cfg = ct.configuration()
    if from_note:
        ident = memory.rid(from_note)
        need(not any(why for _, why in chain(cfg, ident)), "The source note is not in force.")
    card = {
        "task": task_name(task),
        "scope": declared(scope),
        "tool": rec["name"],
        "digest": rec["digest"],
        "settings": settings,
        "evidence": list(evidence),
        "invalid_if": line(invalid_if, 200),
        "source_note": from_note,
    }
    head = f"[variant:{card['task']} {written(scope)}] use {rec['name']}"
    text = f"{head}\n{json.dumps(card, sort_keys=True)}"
    if shared:
        text = f"[shared] {text}"
    return proposals.propose([{"text": text, "source": source, "kind": "decision"}], project)


def own(file):
    """One of the two files above. The setup does not set them aside, so the message says to."""
    try:
        return read(home() / file, {})
    except Damaged:
        why = f"the private file {file} of your profile is damaged: move it away"
        raise Damaged(why) from None


def seen(space):
    return own(SEEN).get(space, {})


def mark(space, task):
    """How seen() tells the task of a variant: by a digest, not by its words."""
    return sha(encode([space, task]))


def remember(space, found):
    """Which identifiers were variants, and of what. It only helps to say what became of them."""
    with lock():
        data = own(SEEN)
        now = {**data.get(space, {}), **found}
        if now != data.get(space):
            save(home() / SEEN, {**data, space: now})


def noting(given, approve):
    """Approve, and note the identifiers of the variants that were saved."""
    drafts = {r["id"]: r for r in proposals.stored()[0]}
    out = approve(given)
    for row in out["approved"]:
        with contextlib.suppress(*kept.SILENT, IndexError):
            rec = drafts[row["id"]]
            # A withdrawal has no note.
            card = rec["notes"] and parse(rec["notes"][0]["text"])
            if card and row["verified"]:
                with brains.using(memory.destination(rec)):
                    ident = row["observe"][0]["record_id"]
                    space = ct.space(ct.configuration())
                    remember(space, {ident: mark(space, card["task"])})
    return out


def combination(space, row, card):
    """What was tried: what the note says, for which project, the edition of its tool included. Not
    its identifier: the same words approved again are the same combination.
    """
    return sha(encode([space, recall.owner(row["text"], row.get("project")), card]))


def environment(code):
    """Whether an exit code says that the program did not run or was stopped, not that it failed:
    not runnable, not found, or a signal, also as a shell reports it.
    """
    return code < 0 or code in (126, 127) or 128 < code <= 192


def refused(key):
    return own(REFUSED).get(key, {}).get("reason")


def refuse(key, ident, reason):
    """Write down why, without anything of the task: it is not tried again until something changes."""
    with lock():
        data = own(REFUSED)
        save(home() / REFUSED, {**data, key: {"variant": ident, "reason": reason, "date": utc()}})


def waiting(task, project):
    """(identifier, scope) of the variants of a task, of this project or shared, that the memory does
    not have yet.
    """
    out = []
    for rec in [*proposals.stored()[0], *proposals.queued()]:
        for note in rec["notes"]:
            card = parse(note["text"])
            field = note.get("fields", {}).get("project")
            mine = recall.owner(note["text"], field) in (None, project)
            if card and mine and card["task"] == task and rec["operation"] != "withdraw":
                out.append((rec["id"], card["scope"]))
    return list(dict(out).items())


def found(cfg, task, scope, project):
    """Identifiers that a search locates, those of the scope asked first, and those seen before."""
    marks = [f"[variant:{task} {written(scope)}]", f"[variant:{task} "]
    queries = [("search", m) for m in marks]
    if project and recall.reads_fields(cfg):
        queries += [("search", m, {"project": project}) for m in marks]
    rows = [] if ct.is_new(cfg) else ct.recall(cfg, queries, WINDOW)["records"]
    idents = [r["record_id"] for r in rows if (parse(r["text"]) or {}).get("task") == task]
    space = ct.space(cfg)
    before = [i for i, what in seen(space).items() if what == mark(space, task)]
    return list(dict.fromkeys(idents + before))


def leaving():
    """Notes whose withdrawal or correction the person approved, and the memory does not have yet:
    every one that each operation replaces.
    """
    changes = (e["retire"] for e in proposals.queued() if e.get("retire"))
    return {ident for change in changes for ident, _ in memory.targets(change)}


def retired(ident):
    """Why a note no longer counts here although the memory may still have it, or None. Asked of
    every note a variant rests on: its own, its source and that of its tool.
    """
    if kept.withdrawn_here(ident):
        return "was withdrawn"
    if ident in leaving():
        return "has a withdrawal approved that still waits for the memory"
    return None


def tool_note(rec):
    """The identifier of the note of a kept tool, or None if it is not known."""
    note = rec.get("note") or {}
    with contextlib.suppress(*kept.SILENT):
        with brains.using(note.get("memory") or brains.current()):
            sent = note.get("date") and kept.delivered(ct.configuration(), rec, note["date"])
            return note.get("id") or sent
    return None


def chain(cfg, source):
    """(identifier, why it no longer counts or None) of the notes a variant rests on: its source and,
    while that is a variant, the source of that one. It stops at the first that no longer counts.
    """
    passed = set()
    while source and source not in passed:
        passed.add(source)
        why = retired(source)
        row = None if why else live(cfg, [source])[source]
        if not row:
            yield source, why or "was withdrawn"
            return
        yield source, None
        source = (parse(row["text"]) or {}).get("source_note")


def lapsed(cfg, ident, source):
    """Why a variant no longer counts, by its note or by one it rests on, or None. Nothing of
    its card is told before this is asked.
    """
    why = retired(ident)
    if why:
        return why
    for note, why in chain(cfg, source):
        if why:
            return f"{'its source note' if note == source else 'a note it rests on'} {why}"
    return None


def gone(job):
    """Whether the variant of a task, or a note it rests on, no longer counts. False if nothing
    can be known: a memory that does not answer.
    """
    held = job.get("variant")
    if not held:
        return False
    idents = [held["id"], *held.get("sources", ())]
    if any(retired(i) for i in idents):
        return True
    with contextlib.suppress(*kept.SILENT):
        with brains.using(job["memory"]):
            return not all(live(ct.configuration(), idents).values())
    return False


def scrub():
    """A lesson that waits for the person names the evidence of its variant, in the words of its
    card. Once the variant is retired, they leave the profile: the lesson keeps the identifiers.
    """
    from . import jobs  # which imports this module

    for rec in proposals.stored()[0]:
        note = rec["notes"][0] if rec["notes"] else {}
        source = note.get("source", "")
        if EVIDENCED not in note.get("text", "") or not source.startswith("savia2:"):
            continue
        job = None
        with contextlib.suppress(*kept.SILENT):
            job = jobs.load(source.removeprefix("savia2:").removesuffix(consent.SUFFIX))
        if not job or not gone(job):
            continue
        with lock():
            now = read(proposals.place(rec["id"]))
            if not now:
                continue
            had = [*now.pop("before", []), now["notes"][0]["text"]]
            now["notes"][0]["text"] = now["notes"][0]["text"].rsplit(EVIDENCED, 1)[0]
            proposals.erase(had)
            save(proposals.place(rec["id"]), now)


def unfit(cfg, row, card, project, failed=True):
    """Why this variant, read just now, cannot be used. None if it can, with its tool."""
    why = lapsed(cfg, row["record_id"], card["source_note"])
    if why:
        return why, None
    try:
        rec = kept.find(card["tool"], recall.owner(row["text"], row.get("project")) or None)
    except Stop:
        return "its tool is not kept here, or was altered", None
    if rec["digest"] != card["digest"]:
        return "another version of the tool", None
    if rec["changes"]:
        return "its tool changes things", None
    state = kept.standing([rec]).get(rec["name"])
    if state == "withdrawn":
        return "the note of its tool was withdrawn", None
    if state == "silent":
        return "the note of its tool could not be checked", None
    note = tool_note(rec)
    left = note and retired(note)
    if left:
        return f"the note of its tool {left}", None
    why = failed and refused(combination(ct.space(cfg), row, card))
    if why:
        return f"rejected before ({why}), and nothing has changed since", None
    return None, rec


def looked(task, scope, project, skip):
    """(those that can be used, newest first, and why each of the others cannot)."""
    cfg = ct.configuration()
    space = ct.space(cfg)
    idents = found(cfg, task, scope, project)
    before = seen(space)
    rows = live(cfg, idents) if idents else {}
    usable, out, noted = [], [], {}
    for ident in idents:
        row = rows[ident]
        if not row or kept.withdrawn_here(ident):
            out.append(f"{ident} withdrawn")
            continue
        if recall.owner(row["text"], row.get("project")) not in (None, project):
            continue
        card = parse(row["text"])
        if not card or card["task"] != task:
            if ident in before:
                out.append(f"{ident} no longer a variant of this task")
            continue
        noted[ident] = mark(space, task)
        why = lapsed(cfg, ident, card["source_note"])
        if why:
            out.append(f"{ident} {why}")
            continue
        if card["scope"] != scope:
            out.append(f"{ident} other scope ({written(card['scope'])})")
            continue
        why, rec = (skip[ident], None) if ident in skip else unfit(cfg, row, card, project)
        if why:
            out.append(f"{ident} {why}")
        else:
            key = combination(space, row, card)
            usable.append((row.get("observed_at") or "", ident, card, rec, key))
    if noted:
        remember(space, noted)
    return sorted(usable, key=lambda u: u[:2], reverse=True), out


def pick(task, scope, skip=()):
    """(the variant to use or None, one line that says why). No model takes part."""
    task, scope, skip = task_name(task), declared(scope), dict(skip)
    project = projects.active()
    out = [
        f"{i} pending" + ("" if s == scope else " (other scope)") for i, s in waiting(task, project)
    ]
    usable = []
    try:
        need(brains.table()["default"], "No memory chosen yet.")
        usable, others = looked(task, scope, project, skip)
        out += others
        trouble = None
    except Damaged as e:
        trouble = f"{e}. No variant could be checked"
    except kept.SILENT:
        trouble = "the memory did not answer, so no variant could be checked"
    older = [f"{u[1]} older, kept as the fallback" for u in usable[1:]]
    told = "; ".join(out + older)
    told = f" Excluded: {told}." if told else ""
    if not usable:
        why = trouble or f"no rule in force for {task} with {written(scope)}"
        return None, f"Review: {why}.{told}"
    _, ident, card, rec, key = usable[0]
    why = (
        f"Variant {ident}: in force, its scope {written(scope)} is that of the task and "
        f"{rec['name']} has the digest it names ({rec['digest'][:16]}).{told}"
    )
    return {"id": ident, "card": card, "rec": rec, "key": key, "project": project}, why


def choose(task, scope):
    """The way for a task with its scope declared."""
    chosen, why = pick(task, scope)
    if not chosen:
        return {"way": "review", "why": why}
    asked = [x for k in sorted(scope) for x in ("--scope", f"{k}={scope[k]}")]
    command = shlex.join(["./savia", "variant", "run", task_name(task), *asked])
    return {"way": "variant", "variant": chosen["id"], "why": why, "run": f"{command} -- ARGS"}


def run(task, scope, args, extra=b""):
    """Choose, check and run. A variant that fails gives way to the one before that still holds.

    The tool receives its settings first, as --settings=JSON, and then the arguments of the task.
    """
    skip = {}
    while True:
        chosen, why = pick(task, scope, skip)
        if not chosen:
            return {"way": "review", "why": why}
        ident, rec = chosen["id"], chosen["rec"]
        settings = "--settings=" + json.dumps(chosen["card"]["settings"], sort_keys=True)
        try:
            where = kept.place(rec["project"] or chosen["project"])
            code, raw = kept.execute(rec, [settings, *args], where, extra)
        except (OSError, subprocess.TimeoutExpired):
            # It may not happen again: it is set aside for this call only.
            skip[ident] = "could not run just now"
            continue
        if environment(code):
            skip[ident] = "could not run just now"
            continue
        if code == UNDECIDED:
            why += " The tool could not decide these inputs."
            return {"way": "review", "variant": ident, "why": why}
        if code:
            refuse(chosen["key"], ident, f"exit {code}")
            continue
        brief.count("tool", name=rec["name"])
        return {"way": "variant", "variant": ident, "why": why, "passed": True, **brief.report(raw)}


def usable(ident, scope, again=True):
    """The variant a mandate uses, if it is in force now and of the scope that the mandate
    declares. With `again`, one that failed its check is not taken. A mandate records only HELD:
    its scope is not among them, and the key tells that the card has not changed, scope included.
    """
    cfg = ct.configuration()
    row = live(cfg, [memory.rid(ident)])[ident]
    need(row and not kept.withdrawn_here(ident), f"The variant {ident} was withdrawn.")
    card = parse(row["text"])
    need(card, "That note is not a variant.")
    why = lapsed(cfg, ident, card["source_note"])
    need(not why, f"The variant {ident} cannot be used: {why}.")
    need(
        scope is None or card["scope"] == declared(scope),
        f"The variant {ident} is of another scope ({written(card['scope'])}).",
    )
    project = projects.active()
    need(
        recall.owner(row["text"], row.get("project")) in (None, project),
        "That variant belongs to another project.",
    )
    why, _ = unfit(cfg, row, card, project, again)
    need(not why, f"The variant {ident} cannot be used: {why}.")
    return {
        "id": ident,
        "version": row["version"],
        "key": combination(ct.space(cfg), row, card),
        "sources": [i for i, _ in chain(cfg, card["source_note"])],
        **{k: card[k] for k in ("task", "scope", "tool", "digest", "settings", "evidence")},
    }
