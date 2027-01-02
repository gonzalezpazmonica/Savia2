"""Proposals: what Savia2 would save, correct or withdraw, waiting for the person to say yes.

One file for each, with one fact. The yes belongs to the digest of what was shown: if anything
changes, it no longer counts. Approving moves the file to the outbox, and rejecting deletes it.
"""

import contextlib
import hmac
import json
import os

from . import brains, consent, memory, projects, recall
from . import transport as ct
from .base import (
    Damaged,
    Refused,
    Stop,
    encode,
    home,
    lock,
    need,
    private,
    read,
    save,
    sha,
)

FOLDER = "proposals"
FIELDS = ("id", "date", "notes", "project", "memory", "operation", "kind", "retire")
NEXT = (
    "Nothing is saved yet. The person decides, at a moment that does not cut their work. "
    f"{consent.HOW} Without that tool, write the same with numbered options and wait. "
    "✓: ./savia memory approve ID --digest DIGEST. ✎: propose the new text and reject this one. "
    "✗: ./savia memory reject ID. No answer is not a yes."
)
# How many notes one correction can replace. Cortex sets the same limit.
MOST = 20
KEPT = (
    "kept as history: ./savia memory read ID --history shows it. What a program concluded from it is "
    "withdrawn"
)
# Cortex does not say before the change which note came from which.
KEPT_SEVERAL = KEPT + ". If one of the replaced notes came from another of them, it is erased"
ERASED = "erased from the memory"
OLD_TOLD = (
    " In the line in their language, say also whether the old text is kept or erased (`old_text`) "
    "and, to withdraw, how many earlier versions are erased with it."
)
MANY_TOLD = (
    " When one note replaces several, the old text of the question is the whole `replaces.text`, "
    "with its + lines."
)
# Without labels in the text, the question has to say them.
FIELDS_TOLD = (
    " In the line in their language, say its project, or that it is for all, and its class."
)


def folder():
    return private(home() / FOLDER)


def place(ident):
    return folder() / (ident + ".json")


def stored():
    """(proposals that can be read, names of those that cannot), oldest first."""
    rows, damaged = [], []
    for path in folder().glob("p-*.json"):
        try:
            rec = read(path, keys=FIELDS)
            if rec:
                rows.append(rec)
        except Damaged:
            damaged.append(path.stem)
    return sorted(rows, key=lambda r: (r["date"], r["id"])), sorted(damaged)


def queued():
    """What was approved and the memory has not confirmed yet."""
    for path in sorted(private(home() / memory.OUTBOX).glob("*.json")):
        with contextlib.suppress(Stop, KeyError, TypeError, AttributeError):
            entry = read(path)
            if memory.approved(entry):
                yield entry


def draft(item, project, kind=None, retire=None):
    """A proposal for one note, with the text exactly as it would be saved."""
    rec = {
        "date": memory.instant(),
        "notes": [{k: v for k, v in item.items() if v is not None}] if item else [],
        "project": project,
        "memory": None,
        "operation": "save" if retire is None else "correct" if item else "withdraw",
        "kind": kind or (item or {}).get("kind"),
        "retire": retire,
    }
    try:
        rec["project"] = project or projects.active()
        rec["memory"] = brains.current() if brains.table()["default"] else None
    except Damaged:
        # The configuration is broken, not the note. Where it belongs is settled later.
        rec["project"] = project or os.environ.get("SAVIA2_PROJECT") or None
        return {**rec, "folder": os.getcwd()}
    return {**rec, "notes": memory.tag(rec["notes"], rec["project"], rec["memory"])}


def settled(rec):
    """Give its project to what was said while the configuration was broken. Until then it has no
    digest: nobody can approve a text that is not final.
    """
    try:
        brains.table()
        project = rec["project"] or projects.at(rec["folder"])
    except Damaged:
        return rec
    rec = {k: v for k, v in rec.items() if k != "folder"}
    return labelled({**rec, "project": project})


def labelled(rec):
    """Its final text. The one it had joins those written down: outputs may hold any of them."""
    notes = memory.tag(rec["notes"], rec["project"], rec["memory"])
    had = [*rec.get("before", []), *(n["text"] for n in rec["notes"])]
    return {**rec, "notes": notes, "before": list(dict.fromkeys(had))}


def same(a, b):
    def what(r):
        r = consent.plain(r)
        rows = [{k: v for k, v in n.items() if v is not None} for n in r["notes"]]
        # Without a project yet, only what was said in the same folder is known to be the same.
        where = r["project"] or r.get("folder")
        return [rows, where, *(r.get(k) for k in ("operation", "retire"))]

    return what(a) == what(b) and (a["memory"] == b["memory"] or None in (a["memory"], b["memory"]))


def join(rec, known, sent):
    """The proposal that already says the same, approved or not, or None. It takes over the earlier
    text of this one, so that rejecting it deletes both. Call it with the lock taken.
    """
    # What was approved goes first: a cut may have left its pending copy, which is about to go.
    files = [(memory.outbox(r), r) for r in sent] + [(place(r["id"]), r) for r in known]
    path, twin = next(((p, r) for p, r in files if same(r, rec)), (None, None))
    if twin:
        had = twin.get("before", [])
        before = list(dict.fromkeys([*had, *rec.get("before", [])]))
        if before != had and path.exists():
            twin["before"] = before
            save(path, twin)
    return twin


def put(recs):
    """Store what is new. Call it with the lock taken."""
    out, known, sent = [], stored()[0], list(queued())
    for rec in recs:
        twin = join(rec, known, sent)
        if twin is None:
            taken = {r["id"] for r in known + sent}
            seed = sha(encode(rec))
            ids = ("p-" + sha(f"{seed}{n}".encode())[:8] for n in range(1000))
            rec["id"] = next(i for i in ids if i not in taken and not place(i).exists())
            save(place(rec["id"]), rec)
            known.append(rec)
        out.append(twin or rec)
    return out


def room(notes):
    """A yes that nobody checked is written beside the source."""
    for item in notes:
        size = len(item["source"].strip().encode()) + len(consent.SUFFIX.encode())
        need(size <= 1024, "The source is too long.")


def valid(notes):
    """What a caller may give. The fields of a note are set here, never by whoever proposes it."""
    for item in notes:
        need(type(item) is dict and type(item.get("text")) is str, "Each note needs a text.")
        need(item.get("kind") is None or item["kind"] in memory.KINDS, "Unknown kind of note.")
        need("fields" not in item, "Each item needs text and source. The date is optional.")


def propose(notes, project=None, kind=None):
    """One proposal for each note. All of them are valid, or none is stored."""
    need(type(notes) is list and notes, "Give at least one note.")
    valid(notes)
    memory.normalize(memory.tag(notes, project))
    recs = [draft(item, project, kind) for item in notes]
    for rec in recs:
        # Its final text, which carries the project.
        memory.normalize(memory.tag(rec["notes"], rec["project"]))
        room(rec["notes"])
    gather()
    with lock():
        return answer(put(recs))


def together(cfg, rows, item):
    """One row for the notes that a correction replaces: what they share, and every text, whole."""
    if len(rows) == 1:
        return rows[0]
    need(
        memory.keeps_history(cfg),
        "This memory keeps no history: a correction erases the old text and replaces one note at a "
        "time.",
    )
    cards = any(recall.TOOL_CARD.match(r["text"]) for r in rows)
    need(not cards, "The note of a tool changes on its own, with ./savia tool keep.")
    owners = {recall.owner(r["text"], r.get("project")) for r in rows}
    need(
        len(owners) == 1 or memory.LABEL.match(item["text"].strip()),
        "They belong to different projects. Begin the new text with [project:NAME] or [shared].",
    )
    kinds = {recall.note_class(r) for r in rows}
    return {
        "text": memory.PLUS.join(r["text"] for r in rows),
        "project": owners.pop() if len(owners) == 1 else None,
        "kind": kinds.pop() if len(kinds) == 1 else None,
    }


def amend(notes, ident, version, reason, also=()):
    """Propose to correct or withdraw a note, or to replace up to twenty by one. They are read now:
    the yes covers their texts too.
    """
    asked = [(ident, version), *also]
    need(
        all(type(v) is int and 1 <= v <= 2**53 - 1 for _, v in asked) and len(notes) <= 1,
        "Use the version you read and at most one replacement.",
    )
    need(
        len(asked) <= MOST and len({i for i, _ in asked}) == len(asked),
        f"One note replaces from 1 to {MOST} different notes.",
    )
    need(notes or not also, "Withdraw one note at a time.")
    target = {"id": memory.rid(ident), "version": version}
    target["reason"] = memory.text_field(reason, 1024)
    cfg = ct.configuration()
    need(not cfg["read_only"], "Read-only profile.")
    rows, w = ct.records(cfg, [memory.rid(i) for i, _ in asked])
    same = all(r["text"] is not None and r["version"] == v for r, (_, v) in zip(rows, asked))
    need(
        same and not w,
        "Record withdrawn, with warnings or at an old version. Read it again.",
    )
    valid(notes)
    row = together(cfg, rows, notes[0] if notes else None)
    if also:
        target["also"] = [{"id": i, "version": v} for i, v in also]
    target["text"] = sha(row["text"].encode())
    target.update(memory.foresee(cfg, target, bool(notes)))
    item = notes[0] if notes else None
    project = None
    if item and memory.takes_fields(cfg) and (also or not memory.LABEL.match(row["text"])):
        # A note with fields keeps them when corrected, unless the new text says otherwise.
        project = row.get("project")
        kind = row.get("kind") if row.get("kind") in memory.KINDS else None
        item = {**item, "kind": item.get("kind") or kind}
        if not project and not memory.LABEL.match(item["text"].strip()):
            item["text"] = "[shared] " + item["text"].strip()
    rec = draft(item, project, retire=target)
    need("folder" not in rec, "The configuration is damaged. Run ./savia setup.")
    memory.normalize(rec["notes"])
    room(rec["notes"])
    if notes and rec["notes"][0]["text"] == row["text"]:
        had = {k: row[k] for k in ("project", "kind") if row.get(k)}
        need(
            rec["notes"][0].get("fields", {}) == had,
            "This memory cannot correct a note in only its project or class: it would hold its words "
            "as withdrawn.",
        )
    need(
        not notes or rec["notes"][0]["text"] != row["text"],
        "A correction must bring new content.",
    )
    gather()
    with lock():
        return answer(put([rec]), {ident: row["text"]})


def move_labels(cfg, project):
    """Propose to move the labels of older notes to their fields: up to four at a time, each one a
    correction that the person approves or not. Only those of this project and the shared ones.
    """
    need(memory.takes_fields(cfg), "This memory keeps no fields: its labels stay in the text.")
    need(not cfg["read_only"], "Read-only profile.")
    asked = {"queries": [], "limit": 50, "all": True}
    found = ct.invoke(cfg, "recall", asked)[0]["records"]
    gather()
    taken = {r["retire"]["id"] for r in [*stored()[0], *queued()] if r.get("retire")}
    old = [
        r
        for r in found
        if r["record_id"] not in taken
        and r["text"]
        and recall.movable(r)
        and recall.owner(r["text"]) in (None, project)
    ]
    recs = []
    for row in old[:4]:
        label = memory.LABEL.match(row["text"])
        fields = {"project": label["project"], "kind": label["kind"]}
        item = {
            "text": recall.bare(row["text"]),
            "source": row["source_ref"],
            "date": row["observed_at"],
            "fields": {k: v for k, v in fields.items() if v},
        }
        memory.normalize([item])
        target = {"id": row["record_id"], "version": row["version"]}
        target.update(reason="Its label moves to fields.", text=sha(row["text"].encode()))
        target.update(memory.foresee(cfg, target, True))
        rec = draft(None, label["project"] or project, retire=target)
        need("folder" not in rec, "The configuration is damaged. Run ./savia setup.")
        rec.update(notes=[item], operation="correct", kind=label["kind"])
        room(rec["notes"])
        recs.append(rec)
    with lock():
        texts = {r["record_id"]: r["text"] for r in old[:4]}
        out = answer(put(recs), texts)
    return {**out, "more": len(old) - len(recs)}


def guide(recs):
    """How to ask about these proposals."""
    told = NEXT
    if any("fields" in n for r in recs for n in r["notes"]):
        told += FIELDS_TOLD
    changes = [r["retire"] for r in recs if r["retire"]]
    if changes:
        told += OLD_TOLD
    if any(t.get("also") for t in changes):
        told += MANY_TOLD
    return told


def answer(recs, texts=()):
    rows = [shown(r, dict(texts)) for r in recs]
    withhold(rows)
    return {"proposals": rows, "next": guide(recs)}


def shown(rec, texts):
    """What the person has to see. Without the whole text there is no digest to approve."""
    out = {k: rec[k] for k in ("id", "operation", "project", "kind")}
    for note in rec["notes"]:
        if "fields" in note:
            out.update({k: note["fields"].get(k) for k in ("project", "kind")})
    out["memory"] = rec["memory"]
    with contextlib.suppress(Damaged):
        out["memory"] = memory.destination(rec)
    out["since"] = rec["date"]
    for note in rec["notes"]:
        out.update(text=note["text"], source=note["source"])
        out["date"] = memory.instant(note["date"]) if note.get("date") else rec["date"]
        if recall.unmarked(note["text"]):
            out["warning"] = recall.UNMARKED
    if rec.get("refused"):
        out["refused"] = rec["refused"]
    if rec.get("approved"):
        return {**out, "approved": "It waits for the memory. It needs no other yes."}
    if "folder" in rec:
        return {**out, "blocked": "Its project is not known. Run ./savia setup."}
    target = rec["retire"]
    if target:
        found = texts.get(target["id"])
        out["reason"] = target["reason"]
        out["replaces"] = {"id": target["id"], "version": target["version"], "text": found}
        if target.get("also"):
            out["replaces"]["also"] = target["also"]
        kept = KEPT_SEVERAL if target.get("also") else KEPT
        out["old_text"] = kept if target.get("history") else ERASED
        if rec["operation"] == "withdraw":
            out["earlier_versions_erased"] = target.get("earlier", 0)
        if found is None:
            return {**out, "blocked": "The note it changes cannot be shown now."}
    return {**out, "digest": memory.fingerprint(rec)}


def waiting():
    """For other modules: what waits for the person, never its text."""
    gather()
    keys = ("id", "date", "project", "kind", "operation")
    return [{k: r[k] for k in keys} for r in stored()[0]]


def withhold(rows):
    """A review lesson whose task used a withdrawn note is not quoted, nor offered for a yes."""
    told = [{"source_ref": r["source"], "text": r["text"]} for r in rows if "text" in r]
    lost = recall.lost_sources(told, waiting=True)
    for row in rows:
        if row.get("source") in lost:
            row.pop("digest", None)
            row.update(text=recall.LOST, blocked=recall.LOST + " Reject it.")
            if "replaces" in row:
                row["replaces"] = {**row["replaces"], "text": recall.LOST}


def pending():
    """What waits for the person, since when, with its exact text and its digest."""
    gather()
    recs, damaged = stored()
    rows, down = [], set()
    for rec in recs:
        texts, why = {}, None
        target = rec["retire"]
        if target and rec["memory"] not in down:
            try:
                with brains.using(rec["memory"] or brains.current()):
                    cfg = ct.configuration()
                    found = memory.current(cfg, target)
                    memory.foreseen(cfg, target)
                texts[target["id"]] = found["text"]
            except Refused as e:
                why = str(e)
            except Exception as e:  # one memory that fails must not hide the rest
                down.add(rec["memory"])
                why = memory.reason_of(e)
        row = shown(rec, texts)
        # A lesson still waiting tells of its task as a saved one does.
        notes = [{**n, "source_ref": n["source"]} for n in rec["notes"]]
        held = recall.held_back(notes)
        row.update({"task": signal for signal in held.values()})
        rows.append({**row, **({"blocked": why} if why else {})})
    withhold(rows)
    out = {"proposals": rows}
    if rows:
        out["next"] = guide(recs)
    sent = len(list(queued()))
    if sent:
        out["approved_and_waiting"] = sent
    if damaged:
        out["damaged"] = damaged
    return out


def approve(pairs):
    """Save exactly what was shown. Every digest is checked before anything is written, and where
    the client runs the hook, also that the person said yes to it.
    """
    need(
        pairs and len({i for i, _ in pairs}) == len(pairs),
        "Give each proposal once, with a digest.",
    )
    gather()
    entries, checked = [], consent.watched()
    with lock():
        for ident, digest in pairs:
            rec = find(ident)
            need(
                "folder" not in rec
                and type(digest) is str
                and hmac.compare_digest(memory.fingerprint(rec).encode(), digest.encode()),
                f"{ident} is not what was approved. Show it again with ./savia memory pending.",
            )
            # A digest seen before the withdrawal must not write the old criterion back. A lesson
            # of a task whose fact was withdrawn is still saved, and not quoted.
            said = [{"source_ref": n["source"], "text": n["text"]} for n in rec["notes"]]
            lost = recall.lost_sources(said, criteria=True)
            need(not lost, f"{recall.LOST} Reject {ident}.")
            rec.pop("refused", None)
            if not checked:
                rec = consent.declared(rec)
                memory.normalize(rec["notes"])
            rec = as_before(rec)
            entries.append({**rec, "approved": memory.fingerprint(rec)})
        # Used up first: cut here, the person is asked again.
        consent.spend(pairs) if checked else consent.forget([i for i, _ in pairs])
        for entry in entries:
            # In the outbox first: cut here, the next call finishes the move.
            save(memory.outbox(entry), entry)
            place(entry["id"]).unlink()
    rows, down = [], {}
    for entry in entries:
        row = down.get(entry["memory"]) or finish(entry)
        if row.get("queued"):
            down[entry["memory"]] = row
        rows.append({"id": entry["id"], **row})
    said = consent.CHECKED if checked else f"{consent.DECLARED}: no program checked it"
    return {"verified": all(r["verified"] for r in rows), "approved": rows, "consent": said}


def as_before(entry):
    """The mark of who stated the yes is in the source, and the memory tells one operation from
    another also by its source. If this note was already sent in its other form, it goes in that one:
    it is the same note, saved or withdrawn since. Call it with the lock taken.
    """
    if entry["retire"]:
        # It names the version it changes, so nobody can propose it again once it is done.
        return entry
    other = consent.other(entry)
    with contextlib.suppress(Exception):  # it cannot be known now: gather() asks again
        with brains.using(memory.destination(entry) or brains.current()):
            cfg = ct.configuration()
            if not ct.is_new(cfg):
                # The name that memory.apply() gives to its receipt.
                notes = other["notes"]
                if not memory.takes_fields(cfg):
                    notes = [memory.labelled(n) for n in notes]
                op = memory.key_for(cfg)([memory.normalize(notes), []])
                if (home() / "receipts" / ct.space(cfg) / f"op-{op}.json").exists():
                    return other
    return entry


def finish(entry):
    path = memory.outbox(entry)
    try:
        out = memory.deliver(entry)
    except Refused as e:
        with lock():
            give_back(path, entry, str(e))
        return {"verified": False, "pending": True, "reason": str(e)}
    except Exception as e:  # whatever fails now, what was approved is already safe
        return {"verified": False, "queued": True, "reason": memory.reason_of(e)}
    path.unlink(missing_ok=True)
    return out


def give_back(path, entry, why):
    """What was approved cannot be saved: it waits for the person again, with the reason. The only
    way out of the outbox for an approved entry that was not saved. Call it with the lock taken.
    """
    # Gone meanwhile, another session delivered it or gave it back.
    if path.exists():
        # As it is now: another proposal may have joined it since it was read.
        rec = {k: v for k, v in read(path, entry).items() if k != "approved"}
        save(place(entry["id"]), {**consent.plain(rec), "refused": why})
        path.unlink()


def find(ident):
    need(type(ident) is str and ident.startswith("p-") and ident[2:].isalnum(), "Invalid proposal.")
    rec = read(place(ident), keys=FIELDS)
    if rec is None:
        sent = any(e["id"] == ident for e in queued())
        need(not sent, f"{ident} was already approved. It waits for the memory.")
        raise Stop(f"There is no proposal {ident}. See ./savia memory pending.")
    return rec


def reject(idents):
    """Discard proposals. Their text leaves the profile."""
    idents = [idents] if type(idents) is str else list(dict.fromkeys(idents))
    gather()
    with lock():
        recs = [find(i) for i in idents]
        erase([t for r in recs for t in [*(n["text"] for n in r["notes"]), *r.get("before", [])]])
        consent.forget(idents)
        # Last: cut before, the same order can be given again.
        for rec in recs:
            place(rec["id"]).unlink()
    return {"rejected": idents}


def erase(texts):
    """Outputs of earlier commands that ./savia brief kept with one of these texts."""
    texts = [t for t in texts if t.strip()]
    marks = [m.encode() for t in texts for m in (t, json.dumps(t, ensure_ascii=False)[1:-1])]
    for path in private(home() / "outputs").glob("o-*.log"):
        with contextlib.suppress(OSError):
            if any(m in path.read_bytes() for m in marks):
                path.unlink()


def gather():
    """Put in order what a cut or an earlier Savia2 left. Returns what there is to tell.

    What waited in the outbox without a yes becomes a proposal, one for each note.
    """
    from . import variants  # which uses this module

    variants.scrub()
    box, out = private(home() / memory.OUTBOX), {}
    cut = [p for d in (box, folder()) for p in d.glob("tmp*")]
    if not cut and not any(box.glob("*.json")) and not any(folder().glob("p-*.json")):
        return out
    with lock():
        for path in cut:
            # Both folders are written with the lock taken, so nobody is still writing this one.
            path.unlink(missing_ok=True)
        for path in sorted(box.glob("*.json")):
            try:
                entry = read(path, keys=("date", "notes", "project", "memory"))
                if entry is None:
                    continue
                if memory.approved(entry):
                    place(entry["id"]).unlink(missing_ok=True)
                    form = as_before(entry)
                    if form["notes"] != entry["notes"]:
                        save(path, {**form, "approved": memory.fingerprint(form)})
                elif not trusted(entry):
                    recs = put(unapproved(entry))
                    path.unlink(missing_ok=True)
                    out["proposed"] = out.get("proposed", 0) + len(recs)
            except (Stop, KeyError, TypeError, ValueError, AttributeError, IndexError):
                with contextlib.suppress(FileNotFoundError):
                    path.rename(path.with_suffix(".damaged"))
                out["damaged"] = path.name
        settle()
    return out


def settle():
    """Give their final text to those that waited for their project. Only then is it known whether
    another one says the same. Call it with the lock taken.
    """
    for ident in [r["id"] for r in stored()[0] if "folder" in r]:
        # As it is now: one settled before may have joined it since the list was read.
        final = settled(read(place(ident), keys=FIELDS))
        if "folder" not in final:
            others = [r for r in stored()[0] if r["id"] != ident]
            if join(final, others, list(queued())):
                place(ident).unlink()
            else:
                # Its digest exists from now on.
                save(place(ident), final)


def trusted(entry):
    from . import kept  # which imports memory

    return not entry.get("retire") and bool(entry["notes"]) and kept.vouched(entry)


def unapproved(entry):
    """The proposals of an entry that nobody approved, with their original date."""
    if "operation" in entry:
        return [{k: v for k, v in entry.items() if k != "approved"}]
    recs = []
    for item in entry["notes"]:
        project = entry["project"]
        rec = {
            "date": memory.instant(entry["date"]),
            "notes": [{k: v for k, v in item.items() if v is not None}],
            "project": project,
            "memory": entry["memory"],
            "operation": "save",
            "kind": item.get("kind"),
            "retire": None,
        }
        if entry.get("folder"):
            rec = settled({**rec, "folder": entry["folder"]})
        else:
            rec = labelled(rec)
        # Sent together, nobody knows whether they arrived. A single one leaves its receipt.
        if len(entry["notes"]) > 1:
            rec["attempted"] = True
        memory.normalize(rec["notes"])
        recs.append(rec)
    need(recs, "Unexpected content.")
    return recs
