"""Memory: how what was approved is saved, and how it is confirmed.

Nothing here writes a note on its own. It is proposed (proposals.py), the person approves that exact
text, and then it waits in a private outbox until the memory confirms it. The one exception is the
card of a tool, whose script the person already approved with `tool keep`. How it comes back is in recall.py and its copies are in copies.py. Both stay reachable from here.
"""

import contextlib
import hmac
import re
import secrets
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import brains, components, projects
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
from .recall import LABEL as LABEL
from .recall import WINDOW, bare, owner
from .recall import experience as experience
from .recall import foreign as foreign
from .recall import get as get
from .recall import owned as owned
from .recall import recall as recall
from .recall import rid as rid
from .recall import search as search
from .recall import takes_fields as takes_fields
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
        keys = {"text", "source", "date", "fields"}
        need(
            type(item) is dict and {"text", "source"} <= set(item) <= keys,
            "Each item needs text and source. The date is optional.",
        )
        item = {
            "text": text_field(item["text"], 65536),
            "source_ref": text_field(item["source"], 1024),
            "observed_at": instant(item["date"]) if item.get("date") is not None else None,
            # Only what a note has: without them it is the same request as before.
            **{k: text_field(v, 128) for k, v in (item.get("fields") or {}).items()},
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


def keeps_history(cfg):
    """Whether correcting a note keeps what it said before. The rehearsal of the engine decides it."""
    return bool(cfg.get("history") and cfg.get("read")) and takes_fields(cfg)


def targets(target):
    """The identifier and the version of every note that an operation replaces or withdraws."""
    return [(rid(r["id"]), r["version"]) for r in (target, *target.get("also", ()))]


# Between two old texts, when one note replaces several: on its own line, as the arrow of a question.
PLUS = "\n+\n"


def replaced(body):
    return [t for note in body["observe"] for t in note.get("replaces", ())]


def linked(result, body):
    """The answer of a correction that keeps history, with the notes it replaced in its receipt."""
    olds = replaced(body)
    if not olds:
        return result, []
    (new,) = result["observe"]
    # What was replaced leaves the current notes: its version moves on as if withdrawn.
    rows = [
        {
            "record_id": t["record_id"],
            "version": t["expected_version"] + 1,
            "receipt": new["receipt"],
            "state": "replaced",
        }
        for t in olds
    ]
    result = {**result, "retire": rows}
    problem = result.pop("watermark_problem", None)
    return result, [ct.safe_code(str(problem).partition(":")[0])] if problem else []


NOT_KEPT = "{} of the replaced notes came from another one: Cortex erased it instead of keeping it."


def follows(cfg, prev, body):
    """Each replaced note leads to the new one. Returns what to say of those that were not kept."""
    olds = [t["record_id"] for t in replaced(body)]
    if not olds:
        return []
    new, erased = prev["receipt"]["observe"][0]["record_id"], []
    for row in ct.standing(cfg, olds):
        need(row.get("replaced_by") == new, "The old note does not lead to the new one.")
        if row["status"] == "withdrawn":
            erased.append(row["record_id"])
    note_phrases(cfg, prev, erased)
    return [NOT_KEPT.format(len(erased))] if erased else []


def check(cfg, prev, body):
    # First: whatever else is found, what was erased is known from here on.
    unkept, result = follows(cfg, prev, body), prev["receipt"]
    sides = ("observe", "retire")
    olds = body["retire"] or replaced(body)
    body = {**body, "retire": olds}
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
                    all(item[k] == doc[k] for k in ("source_ref", "observed_at", "text"))
                    and all(item.get(k) == doc.get(k) for k in ("kind", "project")),
                    "Reading it back gave something else. Check Cortex.",
                )
            else:
                need(
                    row["record_id"] == item["record_id"]
                    and row["state"] in ("withdrawn", "replaced")
                    and doc["text"] is None
                    and doc["withdrawn_at"],
                    "Withdrawal not verified.",
                )
    return [*warnings, *unkept]


def confirm(condition, why):
    """The memory has moved on since this receipt. Repeating the request cannot help."""
    if not condition:
        raise Refused(why)


DIGITS = 16


def fingerprint(entry):
    """What a yes covers: everything that is saved and what it replaces, word for word."""
    rows = [
        [n["text"], n["source"], instant(n["date"] if n.get("date") else entry["date"])]
        # Its fields are saved too. A note without them has the digest it always had.
        + ([n["fields"]] if "fields" in n else [])
        for n in entry["notes"]
    ]
    keys = ("operation", "project", "kind", "memory", "retire")
    return sha(encode([rows, *(entry.get(k) for k in keys)]))[:DIGITS]


def approved(entry):
    return type(entry.get("approved")) is str and entry["approved"] == fingerprint(entry)


def apply(entry):
    """One verified operation, only with the yes of the person to these very words.

    Asked again with an unknown result, it recovers the same operation instead of repeating it.
    """
    from . import kept  # which builds on this module

    # Checked on what is about to be written, not on what was seen earlier.
    card = not approved(entry)
    need(not card or kept.vouched(entry), "Nobody approved this. See ./savia memory pending.")
    target = entry.get("retire")
    retire = []
    if target:
        need(len(entry["notes"]) <= 1, "Use at most one replacement.")
        reason = text_field(target["reason"], 1024)
        retire = [
            {"record_id": ident, "expected_version": version, "reason": reason}
            for ident, version in targets(target)
        ]
    # What the person was told: the old text stays as history, or it is erased.
    history = bool(target and target.get("history"))
    need(entry["notes"] or retire, "Empty operation.")
    with lock():
        cfg = ct.configuration()
        need(not cfg["read_only"], "Read-only profile.")
        notes = entry["notes"]
        if not takes_fields(cfg):
            # The memory changed since it was approved: the same project and class, as labels.
            notes = [labelled(n) for n in notes]
        observations = normalize(notes)
        if ct.is_new(cfg):
            ct.init(cfg)
        digest = key_for(cfg)
        op = digest([observations, retire, *(["history"] if history else [])])
        path = home() / "receipts" / space(cfg) / ("op-" + op + ".json")
        try:
            prev = read(path, keys=("operation", "date", "state"))
        except Damaged:
            path.rename(path.with_suffix(".damaged"))
            prev = None
        again = prev is not None
        if not again:
            prev = {"operation": op, "date": entry["date"], "state": "pending"}
        body = {"schema_version": 1, "observe": [], "retire": []}
        for kind, items in (("observe", observations), ("retire", retire)):
            for idx, item in enumerate(items):
                data = dict(item, idempotency_key="s2-" + digest([op, kind, idx]))
                if kind == "observe" and data["observed_at"] is None:
                    data["observed_at"] = prev["date"]
                body[kind].append(data)
        if history:
            # In one step: the new note, and the old ones as what it said before.
            olds = [{k: r[k] for k in ("record_id", "expected_version")} for r in body["retire"]]
            body["observe"][0]["replaces"], body["retire"] = olds, []
        cached = "receipt" in prev
        if not cached:
            if target:
                old = current(cfg, target, observations, again)
                need(
                    not card
                    or old["text"] is None
                    or kept.card_of(old["text"], old.get("project")),
                    "Only the card of a tool changes without a proposal.",
                )
                if old["text"] is not None and not card:
                    foreseen(cfg, target)
                # Once withdrawn the text is gone, and a second try still has to know the tool.
                # A newer edition from `tool keep` settles what waits by itself.
                edition = card and observations
                tool = None
                if old["text"] and not edition:
                    tool = kept.card_of(old["text"], old.get("project"))
                if old["text"] and cfg["kind"] != "dome":
                    prev["phrases"] = phrases(cfg, target, old["text"], observations)
                    prev["others"] = others(cfg, target, observations)
                    prev["concluded"] = concluded(cfg, target, observations)
                if tool:
                    prev["tool"] = {**tool, "since": old["observed_at"]}
            elif entry.get("attempted") and not again:
                found = arrived(cfg, body["observe"][0])
                if found:
                    return {"verified": True, "already_recorded": True, "observe": [found]}
            save(path, prev)
        try:
            if not cached:
                send(cfg, path, prev, body, again and target and old["text"] is None)
            warnings = check(cfg, prev, body)
        except Refused as e:
            # What it withdrew is still withdrawn, whatever happened to its new note since.
            if not prev.get("stopping"):
                raise
            refused = e
        else:
            refused = None
            if prev["state"] != "verified":
                prev.update(state="verified", verified_at=utc())
                save(path, prev)
    aside = stop(path, prev, target, observations) if prev.get("stopping") else None
    if refused:
        raise refused
    return {
        "operation": op,
        "verified": True,
        "already_recorded": cached,
        **prev["receipt"],
        "warnings": list(dict.fromkeys(prev["warnings"] + warnings)),
        **({"set_aside": aside} if aside else {}),
    }


# Cortex also withdraws what a program concluded from a note, and does not say which notes those
# were: they are found by looking at every note before and after.
UNSEEN = (
    "This memory is too large to read whole: Savia2 could not note what else Cortex withdrew with "
    "it, so a conclusion drawn from it could be saved again under other labels."
)


def every_text(cfg):
    """Every text the memory holds, history included, by note. Read here and written nowhere. None
    when it is over the limit of one reading.
    """
    cmd = [str(Path(cfg["repo"]) / "src/cli.ts"), "export", *ct.paths(cfg)]
    try:
        out, _ = ct.run(cfg, cmd, {"history": True} if cfg.get("history") else {})
    except Stop as e:
        if "LIMIT_EXCEEDED" not in str(e):
            raise
        return None
    texts = {r["id"]: r["text"] for r in out["records"] if r["text"] is not None}
    # What a note said before it was corrected comes apart, and leaves with it all the same.
    return {**texts, **{r["record_id"]: r["text"] for r in out.get("history", ())}}


def others(cfg, target, observations):
    """The phrase of every other note, as a digest, to know afterwards which left with these."""
    found = every_text(cfg)
    if found is None:
        return None
    ours = {ident for ident, _ in targets(target)}
    left = {"", *(phrase(item["text"]) for item in observations)}
    said = {i: phrase(t) for i, t in found.items() if i not in ours}
    return {i: seal(cfg, s) for i, s in said.items() if s not in left}


def concluded(cfg, target, observations):
    """The phrases, as digests, of what was concluded from these notes, as the edition tells them.
    None when it cannot. It counts only where the two readings of note_cascade() do not reach.
    """
    try:
        texts = ct.concluded(cfg, [ident for ident, _ in targets(target)])
    except Stop:
        # It does not keep the person from erasing: note_cascade() says what could not be noted.
        return None
    if texts is None:
        return None
    left = {"", *(phrase(item["text"]) for item in observations)}
    return sorted(seal(cfg, s) for s in {*map(phrase, texts)} - left)


def note_cascade(cfg, prev):
    """Note the phrases of the notes that are no longer there, and forget the rest. What the edition
    told as concluded counts when the readings cannot be compared, or leave history out.
    """
    if "others" not in prev:
        return []
    before, found = prev["others"], None
    if before is not None:
        found = every_text(cfg)
    gone, told = set(), prev.get("concluded")
    if found is not None:
        gone = {before[ident] for ident in before.keys() - found.keys()}
    if told is not None and (found is None or not cfg.get("history")):
        gone.update(told)
    for digest in gone:
        save(phrase_file(cfg, digest), {"date": prev["date"]})
    del prev["others"]
    prev.pop("concluded", None)
    return [] if found is not None or told is not None else [UNSEEN]


def send(cfg, path, prev, body, withdrawn):
    """Ask the memory and write down its receipt. From the moment the note of a tool is withdrawn
    until what waits to say it again is set aside, `stopping` says when: cut, asking again ends it.
    """
    # What a correction keeps as history is not withdrawn: it can be said again. See follows().
    gone = () if replaced(body) else prev.get("phrases", ())
    if withdrawn:
        # An earlier try withdrew it, whatever becomes of this one.
        note_phrases(cfg, prev, gone)
        note_cascade(cfg, prev)
    try:
        if any(held(cfg, item) for item in body["observe"]):
            ct.fail("WITHDRAWN_BEFORE")
        result, w = ct.invoke(cfg, "batch", body)
        result, more = linked(result, body)
        w = [*w, *more]
    except Refused:
        if withdrawn and prev.get("tool"):
            # An earlier try withdrew it and its answer was lost. Its receipt goes after stopping.
            prev["stopping"] = instant()
        else:
            # Nothing was applied, so there is nothing to recover.
            path.unlink(missing_ok=True)
        raise
    except Stop as exc:
        if str(exc).startswith("Cortex · "):
            prev.update(state="unconfirmed", warning=str(exc))
            save(path, prev)
        raise
    # Before the receipt: cut between the two, asking again comes back here.
    note_phrases(cfg, prev, gone)
    w = [*w, *note_cascade(cfg, prev)]
    prev.update(receipt=result, warnings=w, state="applied_unverified")
    prev.pop("warning", None)
    if prev.get("tool"):
        prev["stopping"] = instant()
    save(path, prev)


def stop(path, prev, target, observations):
    """Set aside what waits to say again a note already withdrawn. Outside the lock, which cannot
    be taken twice.
    """
    from . import kept  # which builds on this module

    where = brains.current() if brains.table()["default"] else None
    new = None
    if observations:
        # Without a receipt its new note is not known. The old one leads to it if it is there.
        rows = prev["receipt"]["observe"] if "receipt" in prev else [{"record_id": target["id"]}]
        new = {**observations[0], "record_id": rows[0]["record_id"]}
    aside = kept.cancel(prev["tool"], where, prev["stopping"], new)
    with lock():
        if "receipt" in prev:
            save(path, {k: v for k, v in prev.items() if k != "stopping"})
        else:
            path.unlink(missing_ok=True)
    return aside


def foresee(cfg, target, correcting):
    """What the person has to know of the old texts: whether they are kept, and how many earlier
    versions go with a withdrawal. Nothing is added for a memory without history.
    """
    if not keeps_history(cfg):
        return {}
    if correcting:
        return {"history": True}
    count = ct.standing(cfg, [target["id"]])[0].get("earlier_versions", 0)
    return {"earlier": count} if count else {}


def cascade(brain):
    """What to say of what was concluded from a note that goes: Cortex erases it too."""
    try:
        if brains.entry(brain or brains.table()["default"])["kind"] == "dome":
            return ""
    except Stop:
        pass
    return ". What a program concluded from it is erased too"


def foreseen(cfg, target):
    """What the person was told of the old texts is still what would happen."""
    if target.get("history"):
        confirm(
            keeps_history(cfg),
            "This memory no longer keeps history: the old text would be erased. Propose it again.",
        )
    elif keeps_history(cfg):
        count = foresee(cfg, target, False).get("earlier", 0)
        confirm(
            count == target.get("earlier", 0),
            f"It would erase {count} earlier version(s), not what was said. Propose it again.",
        )


def current(cfg, target, observations=(), again=False):
    """The note to correct or withdraw, if it is still the one that was shown. Of several, the first
    one with the text of all of them.
    """
    asked = targets(target)
    try:
        rows, w = ct.records(cfg, [ident for ident, _ in asked])
    except Stop as e:
        # Gone from a dome. Waiting for it would hold back everything else.
        confirm("no such note" not in str(e), "The note is no longer there. Propose it again.")
        raise
    gone = any(r["text"] is None for r in rows)
    old = {**rows[0], "text": None if gone else PLUS.join(r["text"] for r in rows)}
    if gone:
        # On a second try, the first one may have withdrawn it.
        confirm(again, "The note was already withdrawn. Read it again.")
        return old
    confirm(
        [r["version"] for r in rows] == [version for _, version in asked]
        and sha(old["text"].encode()) == target["text"]
        and (again or not w),
        "The note has changed since it was shown. Read it and propose it again.",
    )
    confirm(
        len(rows) > 1 or not observations or old["text"] != observations[0]["text"],
        "A correction must bring new content.",
    )
    return old


def arrived(cfg, item):
    """A note of a batch that an earlier Savia2 sent without learning whether it arrived."""
    asked = [("search", item["text"].splitlines()[0][:200])]
    for row in ct.recall(cfg, asked, 20)["records"]:
        if all(row[k] == item[k] for k in ("text", "source_ref", "observed_at")):
            return {"record_id": row["record_id"], "version": row["version"], "state": "active"}
    return None


def history(limit=10):
    cfg = ct.configuration()
    folder = private(home() / "receipts" / space(cfg))
    rows = sorted(folder.glob("op-*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return [read(p) for p in rows[:limit]]


KINDS = ("decision", "lesson", "preference", "fact", "hypothesis")


STACKED = re.compile(
    rf"\s*\[(?:shared|project:(?P<project>[^\]]*)|{'|'.join(KINDS)})\]\s*", re.IGNORECASE
)


def phrase(text):
    """What a note says, without any of the labels in front of it and as Cortex compares texts."""
    while found := STACKED.match(text):
        text = text[found.end() :]
    return " ".join(unicodedata.normalize("NFC", text).split()).lower()


def seal(cfg, said):
    return key_for(cfg)(["phrase", said])


def phrase_file(cfg, digest):
    return home() / "receipts" / space(cfg) / f"phrase-{digest}.json"


def phrases(cfg, target, text, observations):
    """The phrases of all that each of these notes has said, as digests, by note: a note that is
    erased takes its earlier versions with it. A correction of its labels alone leaves the phrase in
    force.
    """
    idents = [ident for ident, _ in targets(target)]
    # Only `cortex read` is offered with history, and a memory without it has nothing else to erase.
    texts = ct.texts(cfg, idents) if cfg.get("read") else {idents[0]: [text]}
    left = {"", *(phrase(item["text"]) for item in observations)}
    return {i: sorted(seal(cfg, s) for s in {*map(phrase, texts[i])} - left) for i in idents}


def note_phrases(cfg, prev, idents):
    """Cortex marks a withdrawn text word for word, with its labels. The phrase alone is noted here,
    as a digest, so that it is known whatever labels it had and however many.
    """
    for digest in {d for i in idents for d in prev.get("phrases", {}).get(i, ())}:
        save(phrase_file(cfg, digest), {"date": prev["date"]})


# The most that one question to the memory holds: beginnings, and bytes to compare.
BEGINNINGS, COMPARED = 50_000, 100_000_000


def beginnings(names, typed=()):
    """All that Savia2 can have written before a phrase, given the names of the projects.

    A saved text is the label of Savia2, if it put one (see `label` and `tag`), and then what the
    person typed, which may begin with labels too: up to two, with or without spaces. Two that say
    for whom it is are asked for only without the one of Savia2. `typed` are other beginnings to
    ask for, whatever their length.
    """
    marks = ["[shared]", *(f"[project:{n}]" for n in sorted(names))]
    kinds = [f"[{k}]" for k in KINDS]
    own = ["", *(f"{m} {k}".strip() + " " for m in marks for k in ("", *kinds))]
    whom, one = ([x + gap for x in found for gap in ("", " ")] for found in (marks, marks + kinds))
    two = [a + b for a in one for b in one if a not in whom or b not in whom]
    found = [o + t for o in own for t in ("", *typed, *one, *two)]
    return list(dict.fromkeys([*found, *(a + b for a in whom for b in whom)]))


def held(cfg, item):
    """Whether this phrase was withdrawn under any label. What Savia2 withdrew is noted by its phrase.
    What others did, or a Savia2 before those notes, only the memory knows, word for word: it is asked
    for the forms that the phrase can have had. One that cannot tell, through its MCP server or
    without a way to ask, still refuses the very same text.
    """
    if cfg["kind"] == "dome":
        return False
    text = body = item["text"]
    names, typed = {item.get("project"), *projects.table()}, []
    while found := STACKED.match(body):
        names.add(found["project"])
        typed.append(body)
        body = body[found.end() :]
    if not body:
        return False
    if not phrase_file(cfg, seal(cfg, phrase(body))).exists() and not asked_for(
        cfg, body, names - {None}, typed
    ):
        return False
    # A label that moved to the fields leaves its old form withdrawn, while the note is there.
    project = item.get("project") or owner(text)
    rows = ct.recall(cfg, [("search", body.splitlines()[0][:200])], WINDOW)["records"]
    return not any(
        r["text"] and bare(r["text"]) == body and owner(r["text"], r.get("project")) == project
        for r in rows
    )


def asked_for(cfg, body, names, typed):
    """Whether the memory holds as withdrawn one of the forms of this phrase."""
    if cfg["mcp"]:
        return False
    # The same words as now, with all or some of the labels that they begin with.
    typed = [t[: len(t) - len(body)] for t in typed]
    asked = beginnings(names, typed)
    size = max(1, min(BEGINNINGS, COMPARED // (len(body.encode()) + 100)))
    parts = (asked[i : i + size] for i in range(0, len(asked), size))
    question = {"queries": [], "limit": 1, "rest": body}
    return any(
        any(ct.invoke(cfg, "recall", {**question, "withdrawn": part})[0]["withdrawn"] or ())
        for part in parts
    )


OUTBOX = "outbox"


def label(text, kind=None, project=None, extra=""):
    """Tags in the text, for a memory without fields: what belongs to a project is found by them."""
    mark = f"[project:{project}]" if project else "[shared]"
    return f"{mark}{extra}{f' [{kind}]' if kind else ''} {text}"


def fields_in(brain, project=None):
    """The same for a memory by its name, or the one of that project, also while its database
    cannot be opened.
    """
    try:
        brain = brain or projects.memory_of(project) or brains.table()["default"]
        if not brain or brains.entry(brain)["kind"] == "dome":
            return False
        entry = components.ready("cortex")
    except Stop:
        return False
    return bool(entry and entry.get("fields") and not entry["mcp"])


def labelled(item):
    """A note as a memory without fields takes it."""
    if "fields" not in item:
        return item
    fields = item["fields"]
    text = label(item["text"], fields.get("kind"), fields.get("project"))
    return {**{k: v for k, v in item.items() if k != "fields"}, "text": text}


def remember(notes, project=None):
    """Propose one note for each item. Nothing is saved until the person approves it."""
    from . import proposals  # which builds on this module

    return proposals.propose(notes, project)


def change(notes, ident, version, reason, also=()):
    """Propose to correct a note, or to withdraw it if there is no new text. `also` gives the
    identifier and the version of others that the new note replaces too.
    """
    from . import proposals  # which builds on this module

    return proposals.amend(notes, ident, version, reason, also)


def outbox(entry):
    """The file where an operation waits. An approved proposal keeps its number in the name."""
    stem = entry.get("id") or sha(encode(entry["notes"]))[:16]
    return home() / OUTBOX / f"{entry['date'].replace(':', '')}-{stem}.json"


def keep_card(note, project=None):
    """Save the card of a tool. If the memory cannot take it now, it waits and is delivered later."""
    entry = {"date": instant(), "notes": [note], "project": project or projects.active()}
    entry["memory"] = brains.current() if brains.table()["default"] else None
    entry["notes"] = [card(note, entry["memory"])]
    path = outbox(entry)
    with lock():
        save(path, entry)
    try:
        out = deliver(entry)
    except Refused:
        path.unlink(missing_ok=True)
        raise
    except Exception as e:  # whatever fails now, the card is already safe
        return {"verified": False, "queued": True, "reason": reason_of(e)}
    path.unlink(missing_ok=True)
    return out


def card(note, brain):
    """The card of a tool as that memory takes it."""
    return clean(note) if fields_in(brain) else note


def clean(note):
    """A note whose label says for whom it is, with that in its fields instead."""
    found = LABEL.match(note["text"])
    if not found:
        return note
    fields = {"project": found["project"]} if found["project"] else {}
    return {**note, "text": note["text"][found.end() :], "fields": fields}


def reason_of(e):
    return str(e) if isinstance(e, Stop) else "The memory did not answer."


def tag(notes, project, brain=None):
    """Each note as the memory it goes to takes it: project and class as fields, or as labels."""
    fields = fields_in(brain, project)
    rows = []
    for item in notes:
        if "fields" in item:
            rows.append(item)
            continue
        row = {k: v for k, v in item.items() if k != "kind"}
        row["text"] = text = item["text"].strip()
        # A text cannot choose another project: the label belongs to the harness.
        tagged = text.startswith("[shared]") or (project and owned(text, project))
        if fields:
            clean = unlabel(text if tagged else "", item.get("kind"))
            where, kind, body = clean or (project, item.get("kind"), text)
            # What would still begin with a label is content, and needs ours in front.
            if body and not body.startswith(("[shared]", "[project:")):
                found = {"project": where, "kind": kind}
                row.update(text=body, fields={k: v for k, v in found.items() if v})
                rows.append(row)
                continue
        row["text"] = text if tagged else label(text, item.get("kind"), project)
        rows.append(row)
    return rows


def unlabel(text, kind=None):
    """(project or None, class or None, the rest) of a text that begins with our labels."""
    found = LABEL.match(text)
    if not found:
        return None
    body = text[found.end() :]
    if kind and found["kind"] not in (None, kind):
        # Two classes: the one in the text stays there.
        body = f"[{found['kind']}] {body}"
    return found["project"], kind or found["kind"], body


def destination(entry):
    """The memory an operation goes to, or None if none was chosen yet."""
    return entry["memory"] or projects.memory_of(entry["project"]) or brains.table()["default"]


def deliver(entry):
    brain = destination(entry)
    need(brain, "No memory chosen yet. Run ./savia setup.")
    with brains.using(brain):
        return apply(entry)


def withdraws(path):
    """What withdraws a note, also to correct it, goes first: it may stop another one that waits to
    say the same again.
    """
    with contextlib.suppress(Stop, AttributeError):
        return read(path).get("operation") in ("withdraw", "correct")
    return False


def flush(limit=20):
    """Deliver what was approved and still waits, oldest first. One attempt per memory."""
    from . import proposals  # which builds on this module

    found = proposals.gather()
    folder = private(home() / OUTBOX)
    waiting = sorted(folder.glob("*.json"), key=lambda p: (not withdraws(p), p.name))
    out = {"delivered": 0, "waiting": len(waiting), **found}
    down = set()
    for path in waiting[:limit]:
        try:
            entry = read(path, keys=("date", "notes", "project", "memory"))
        except Damaged:
            path.rename(path.with_suffix(".damaged"))
            out["damaged"] = path.name
            continue
        if entry is None or entry["memory"] in down:
            # Delivered meanwhile by another session, or its memory does not answer.
            continue
        try:
            deliver(entry)
            path.unlink(missing_ok=True)
            out["delivered"] += 1
        except Refused as e:
            # Never deleted: a person decides. A card, which has no proposal, is kept aside.
            with lock():
                if approved(entry):
                    proposals.give_back(path, entry, str(e))
                else:
                    with contextlib.suppress(FileNotFoundError):
                        path.rename(path.with_suffix(".refused"))
            out["refused"] = str(e)
        except Exception as e:
            down.add(entry["memory"])
            out["reason"] = reason_of(e)
        out["waiting"] = len(list(folder.glob("*.json")))
    return out


def learn(text, extra, source, project=None):
    """What the harness itself observes: outcomes of methods and changes in their use."""
    from . import proposals  # which builds on this module

    note = label(text, None, project or projects.active(), extra)
    item = {"text": note, "source": source}
    if fields_in(None, project):
        item["kind"] = "lesson"
    return proposals.propose([item], project, kind="lesson")


space = ct.space
