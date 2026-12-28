"""Memory: what is saved and how it is confirmed.

A note waits in a private outbox until the memory confirms it, and is then deleted from there.
How it comes back is in recall.py and its copies are in copies.py. Both stay reachable from here.
"""

import hmac
import os
import re
import secrets
from datetime import datetime, timezone
from uuid import uuid4

from . import brains, projects
from . import transport as ct
from .base import (
    Damaged,
    Refused,
    Stop,
    encode,
    home,
    line,
    lock,
    need,
    private,
    read,
    save,
    sha,
    utc,
)
from .copies import KEEP as KEEP
from .copies import backup as backup
from .copies import bundle as bundle
from .copies import daily_copies as daily_copies
from .copies import raw_copy as raw_copy
from .copies import restore as restore
from .copies import safety_copies as safety_copies
from .recall import experience as experience
from .recall import foreign as foreign
from .recall import get as get
from .recall import owned as owned
from .recall import recall as recall
from .recall import rid as rid
from .recall import search as search
from .recall import view as view


def instant(raw=None):
    if raw is None:
        dt = datetime.now(timezone.utc)
    else:
        need(
            isinstance(raw, str)
            and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,3})?Z", raw),
            "Give a UTC date and time with Z, for example 2026-12-25T12:00:00Z.",
        )
        dt = datetime.fromisoformat(raw[:-1] + "+00:00")
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def references(ids):
    """A task stores references only. They are revalidated at every transition."""
    if not ids:
        return []
    need(len(ids) <= 3 and len(set(ids)) == len(ids), "Choose up to three different references.")
    cfg = ct.configuration()
    refs = []
    rows, w = ct.records(cfg, [rid(i) for i in ids])
    for ident, row in zip(ids, rows):
        need(
            row["text"] is not None and not w,
            "Source withdrawn or with warnings. Rethink the task.",
        )
        refs.append(
            {
                "id": ident,
                "scope": space(cfg),
                "version": row["version"],
                "digest": sha(encode([space(cfg), row])),
            }
        )
    return refs


def text_field(s, limit):
    s = line(s, limit)
    need(len(s.encode()) <= limit, "Over the byte limit of Cortex.")
    return s


def normalize(notes):
    need(type(notes) is list and len(notes) <= 10, "A batch takes up to ten notes.")
    result = []
    for item in notes:
        need(
            type(item) is dict and {"text", "source"} <= set(item) <= {"text", "source", "date"},
            "Each item needs text and source. The date is optional.",
        )
        item = {
            "text": text_field(item["text"], 65536),
            "source_ref": text_field(item["source"], 1024),
            "observed_at": instant(item["date"]) if item.get("date") is not None else None,
        }
        need(item not in result, "Repeated note in the batch.")
        result.append(item)
    return result


def key_for(cfg):
    # Local deduplication key, independent of the withdrawal keys of Cortex.
    p = private(home() / "receipts" / space(cfg) / "key.json")
    try:
        key = bytes.fromhex(read(p) or "")
        need(len(key) == 32, "Unexpected key.")
    except (Stop, ValueError, TypeError):
        # Without it, saving would stop for good. The price of a new one is that a request already
        # made and repeated word for word may be saved twice.
        if p.exists():
            p.rename(p.with_name(f"key.{uuid4().hex[:6]}.damaged"))
        save(p, secrets.token_hex(32))
        key = bytes.fromhex(read(p))
    return lambda v: hmac.digest(key, encode(v), "sha256").hex()


def check(cfg, result, body):
    sides = ("observe", "retire")
    for side in sides:
        need(len(result[side]) == len(body[side]), "The batch lacks some receipts.")
    docs, warnings = ct.records(cfg, [row["record_id"] for side in sides for row in result[side]])
    docs = iter(docs)
    for side in sides:
        for row, item in zip(result[side], body[side]):
            doc = next(docs)
            confirm(
                row["receipt"] and doc["version"] == row["version"],
                "The version in the receipt is no longer current.",
            )
            if side == "observe":
                confirm(
                    row["state"] == "active" and doc["text"] is not None,
                    "This note was already withdrawn. It is not put back.",
                )
                need(
                    all(item[k] == doc[k] for k in ("source_ref", "observed_at", "text")),
                    "Reading it back gave something else. Check Cortex.",
                )
            else:
                need(
                    row["record_id"] == item["record_id"]
                    and row["state"] == "withdrawn"
                    and doc["text"] is None
                    and doc["withdrawn_at"],
                    "Withdrawal not verified.",
                )
    return warnings


def confirm(condition, why):
    """The memory has moved on since this receipt. Repeating the request cannot help."""
    if not condition:
        raise Refused(why)


def change(notes, ident=None, version=None, reason=None, reconcile=False, when=None, resume=False):
    """One verified operation. `when` and `resume` belong to deliveries from the outbox."""
    observations = normalize(notes)
    retire = []
    if ident is not None:
        need(
            type(version) is int and 1 <= version <= 2**53 - 1 and len(observations) <= 1,
            "Use the version you read and at most one replacement.",
        )
        retire = [
            {
                "record_id": rid(ident),
                "expected_version": version,
                "reason": text_field(reason, 1024),
            }
        ]
    need(observations or retire, "Empty operation.")
    with lock():
        cfg = ct.configuration()
        need(not cfg["read_only"], "Read-only profile.")
        if ct.is_new(cfg):
            ct.init(cfg)
        digest = key_for(cfg)
        op = digest([observations, retire])
        path = home() / "receipts" / space(cfg) / ("op-" + op + ".json")
        try:
            prev = read(path, keys=("operation", "date", "state"))
        except Damaged:
            path.rename(path.with_suffix(".damaged"))
            prev = None
        reconcile = reconcile or (resume and prev is not None)
        if prev is None:
            need(not reconcile, "There is no identical operation to reconcile in this destination.")
            prev = {"operation": op, "date": when or instant(), "state": "pending"}
        elif prev["state"] != "verified":
            need(
                reconcile,
                "Earlier operation unconfirmed. Check the destination and repeat it exactly with --reconcile.",
            )
        body = {"schema_version": 1, "observe": [], "retire": []}
        for kind, items in (("observe", observations), ("retire", retire)):
            for idx, entry in enumerate(items):
                data = dict(entry, idempotency_key="s2-" + digest([op, kind, idx]))
                if kind == "observe" and data["observed_at"] is None:
                    data["observed_at"] = prev["date"]
                body[kind].append(data)
        cached = "receipt" in prev
        if not cached:
            if ident and not reconcile:
                old, w = get(cfg, ident)
                need(
                    old["text"] is not None and old["version"] == version and not w,
                    "Record withdrawn, with warnings or at an old version. Read it again.",
                )
                need(
                    not observations or old["text"] != observations[0]["text"],
                    "A correction must bring new content.",
                )
                # Once withdrawn the text is gone, and a second try still has to know the tool.
                from . import kept  # which builds on this module

                card = None if observations else kept.card_of(old["text"])
                if card:
                    prev["tool"] = {**card, "since": old["observed_at"]}
            save(path, prev)
            try:
                result, w = ct.invoke(cfg, "batch", body)
            except Refused:
                # Nothing was applied, so there is nothing to reconcile.
                path.unlink(missing_ok=True)
                raise
            except Stop as exc:
                if str(exc).startswith("Cortex · "):
                    prev.update(state="unconfirmed", warning=str(exc))
                    save(path, prev)
                raise
            prev.update(receipt=result, warnings=w, state="applied_unverified")
            prev.pop("warning", None)
            save(path, prev)
        warnings = check(cfg, prev["receipt"], body)
        gone = None
        if prev["state"] != "verified":
            prev.update(state="verified", verified_at=utc())
            save(path, prev)
            # Only the first time: asked again, it must not undo what was kept since.
            gone = prev.get("tool")
            where = brains.current() if brains.table()["default"] else None
        out = {
            "operation": op,
            "verified": True,
            "already_recorded": cached,
            **prev["receipt"],
            "warnings": list(dict.fromkeys(prev["warnings"] + warnings)),
        }
    if gone:
        # Outside the lock, which cannot be taken twice.
        from . import kept  # which builds on this module

        aside = kept.cancel(gone, gone["since"], where)
        if aside:
            out["set_aside"] = aside
    return out


def history(limit=10):
    cfg = ct.configuration()
    folder = private(home() / "receipts" / space(cfg))
    rows = sorted(folder.glob("op-*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return [read(p) for p in rows[:limit]]


KINDS = ("decision", "lesson", "preference", "fact", "hypothesis")


OUTBOX = "outbox"


def label(text, kind=None, project=None, extra=""):
    """Tags in the text let any client, now or later, find what belongs to a project."""
    mark = f"[project:{project}]" if project else "[shared]"
    return f"{mark}{extra}{f' [{kind}]' if kind else ''} {text}"


def remember(notes, project=None):
    """Save for good. If the memory cannot take it now, it waits here and is delivered later."""
    need(type(notes) is list and notes, "Give at least one note.")
    for item in notes:
        need(type(item) is dict and type(item.get("text")) is str, "Each note needs a text.")
        need(item.get("kind") is None or item["kind"] in KINDS, "Unknown kind of note.")
    normalize(tag(notes, project))
    entry = {"date": instant(), "notes": notes, "project": project, "memory": None}
    try:
        entry["project"] = project or projects.active()
        entry["memory"] = brains.current() if brains.table()["default"] else None
    except Damaged:
        # The configuration is broken, not the note. Where it belongs is settled on delivery.
        entry["folder"] = os.getcwd()
    path = home() / OUTBOX / f"{entry['date'].replace(':', '')}-{sha(encode(notes))[:16]}.json"
    save(path, entry)
    try:
        out = deliver(entry)
    except Refused:
        path.unlink(missing_ok=True)
        raise
    except Exception as e:  # whatever fails now, the note is already safe
        reason = str(e) if isinstance(e, Stop) else "The memory did not answer."
        return {"verified": False, "queued": True, "reason": reason, "notes": len(notes)}
    path.unlink(missing_ok=True)
    return out


def tag(notes, project):
    rows = []
    for item in notes:
        text = item["text"].strip()
        # A text cannot choose another project: the label belongs to the harness.
        tagged = text.startswith("[shared]") or (project and owned(text, project))
        text = text if tagged else label(text, item.get("kind"), project)
        rows.append({**{k: v for k, v in item.items() if k != "kind"}, "text": text})
    return rows


def deliver(entry):
    project = entry["project"]
    if entry.get("folder"):
        project = projects.at(entry["folder"])
    brain = entry["memory"] or projects.memory_of(project) or brains.table()["default"]
    need(brain, "No memory chosen yet. Run ./savia setup.")
    with brains.using(brain):
        return change(tag(entry["notes"], project), when=entry["date"], resume=True)


def flush(limit=20):
    """Deliver what was waiting, oldest first. One attempt per memory."""
    folder = private(home() / OUTBOX)
    waiting = sorted(folder.glob("*.json"))
    out = {"delivered": 0, "waiting": len(waiting)}
    down = set()
    for path in waiting[:limit]:
        try:
            entry = read(path, keys=("date", "notes", "project", "memory"))
        except Damaged:
            path.rename(path.with_suffix(".damaged"))
            out["damaged"] = path.name
            continue
        if entry["memory"] in down:
            continue
        try:
            deliver(entry)
            path.unlink()
            out["delivered"] += 1
        except Refused as e:
            # Kept aside, never deleted: a person decides.
            path.rename(path.with_suffix(".refused"))
            out["refused"] = str(e)
        except Exception as e:
            down.add(entry["memory"])
            out["reason"] = str(e) if isinstance(e, Stop) else "The memory did not answer."
        out["waiting"] = len(list(folder.glob("*.json")))
    return out


def learn(text, extra, source, project=None):
    """What the harness itself observes: outcomes of methods and changes in their use."""
    try:
        note = label(text, None, project or projects.active(), extra)
        return remember([{"text": note, "source": source}], project)
    except Refused:
        return None


space = ct.space
