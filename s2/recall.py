"""Recall: what comes back from the memory, and which project a note belongs to."""

import re
import subprocess

from . import brains, components, consent, contracts, dome, projects
from . import transport as ct
from .base import Stop, line, need


def rid(value):
    """A Cortex identifier, or the path of a note in a dome."""
    need(
        type(value) is str
        and 0 < len(value) <= 300
        and value.isprintable()
        and not value.startswith(("/", "-"))
        and ".." not in value,
        "Invalid reference.",
    )
    return value


def get(cfg, ident):
    rows, w = ct.records(cfg, [rid(ident)])
    return rows[0], w


# What a memory warns of, in words. A code that is not here is given as it is.
WARNED = {
    "WITHDRAWN_BY_LEDGER": "The database of this Cortex is older than its withdrawal ledger: "
    "what was withdrawn since is hidden. See ./savia doctor.",
    "WITHDRAWAL_LEDGER_DAMAGED": "The withdrawal ledger is damaged. See ./savia doctor.",
    "WARNINGS_UNKNOWN": "Cortex could not say whether it has warnings. See ./savia doctor.",
}


def in_words(codes):
    return [WARNED.get(c, f"Cortex warns: {c}.") for c in dict.fromkeys(codes)]


def view(ident, offset=0, limit=1200, history=False):
    need(0 <= offset <= 65536 and 1 <= limit <= 5000, "Range out of bounds.")
    cfg = ct.configuration()
    if history:
        return {**versions(cfg, ident, offset, limit), **of_task(get(cfg, ident)[0])}
    row, w = get(cfg, ident)
    if row["text"] is None:
        return {"id": ident, "version": row["version"], "state": "withdrawn", "warnings": w}
    task = of_task(row)
    text = row.pop("text")
    if lost_sources([{**row, "text": text}]):
        text, offset = LOST, 0
    need(offset <= len(text), "Start is past the end of the text.")
    return {
        **task,
        "data": row,
        "untrusted_text": text[offset : offset + limit],
        "warnings": w,
        "next": offset + limit if len(text) > offset + limit else None,
    }


def of_task(row):
    """Beside a lesson read whole: whether its task is held back."""
    signal = held_back([row]).get(row.get("source_ref")) if row["text"] else None
    return {"task": signal} if signal else {}


def versions(cfg, ident, offset, limit):
    """What a note said before, oldest first. Only when the person asks for it."""
    found, w = ct.invoke(cfg, "history", {"record_id": rid(ident)})
    # A version does not say its source: the note does.
    source = get(cfg, ident)[0].get("source_ref")
    told = [{"source_ref": source, "text": v["text"]} for v in found["versions"] if source]
    lost = lost_sources(told)
    out = []
    for row in found["versions"]:
        text = row.pop("text")
        if text is not None:
            if lost:
                text = LOST
            row["untrusted_text"] = text[offset : offset + limit]
            row["next"] = offset + limit if len(text) > offset + limit else None
        out.append(row)
    state = {"state": found["state"]} if "state" in found else {}
    return {"id": ident, **state, "versions": out, "truncated": found["truncated"], "warnings": w}


def search(query, limit=3, rank=False):
    need(1 <= limit <= 5, "Ask for one to five results.")
    cfg = ct.configuration()
    query = line(query, 300)
    if ct.is_new(cfg):
        return {"state": "new", "references": [], "truncated": False, "warnings": []}
    info, w = ct.invoke(
        cfg,
        "find" if rank else "search",
        {"query": query, "limit": limit},
    )
    return {
        "references": [
            {k: item[k] for k in ("record_id", "version", "source_ref", "observed_at")}
            for item in info["hits"][:limit]
        ],
        "truncated": info.get("truncated"),
        "warnings": w,
    }


def foreign(text, project, field=None):
    """A note of another project. It stays out of sight while you work on this one."""
    return bool(project) and owner(text, field) not in (None, project)


def owned(text, project):
    return text.startswith(f"[project:{project}]")


# What a memory without fields says of a note, at the start of its text. A memory with fields still
# holds it in the notes saved before.
LABEL = re.compile(
    r"\[(?:shared|project:(?P<project>[^\]]*))\] ?"
    r"(?:\[(?P<kind>decision|preference|lesson|fact|hypothesis)\] )?"
)
TOOL_CARD = re.compile(r"(?:\[(?:shared|project:[^\]]*)\] )?\[tool:")


def owner(text, field=None):
    """The project of a note, or None if it is for all of them. Its field says it before its text."""
    found = None if field else LABEL.match(text)
    return field or (found["project"] if found else None)


def bare(text):
    """The text without the label."""
    found = LABEL.match(text)
    return text[found.end() :] if found else text


def takes_fields(cfg):
    """Whether this memory keeps kind and project beside the text. The rehearsal of the engine in
    use decides it, and they can only be read back through the adapter.
    """
    if cfg["kind"] == "dome" or cfg["mcp"]:
        return False
    entry = components.state()["in_use"].get("cortex") or {}
    return bool(entry.get("fields")) and cfg["repo"] == entry["path"]


def reads_fields(cfg):
    """Whether kind and project can be read back: by the adapter, or through `cortex read`."""
    return bool(cfg.get("read")) or takes_fields(cfg)


def once(rows):
    """The same note with its label and without it is shown once. The first one stays."""
    seen = {}
    for row in rows:
        seen.setdefault((owner(row["text"], row.get("project")), bare(row["text"])), row)
    return list(seen.values())


def movable(row):
    """Whether its label can move to the fields: it has none yet and no other label would be left."""
    text = row["text"]
    labelled = LABEL.match(text) and not (row.get("kind") or row.get("project"))
    return bool(labelled) and not TOOL_CARD.match(text) and not LABEL.match(bare(text))


# The order in which the classes take the room of the start. `other` is a note without a class.
CLASSES = ("decision", "preference", "lesson", "fact", "hypothesis", "other")
# The most the start shows of one note.
SHOWN = 300
# The built-in Cortex returns up to fifty hits for one search, and has no way to page past them.
WINDOW = 50
# How many notes of each end of a class are brought from beyond that window.
ENDS = 10
SEE_REST = "./savia memory recall '[CLASS]' with CLASS one of " + ", ".join(CLASSES)


OLDER = (
    "The memory searches fifty notes at a time, so older notes may be neither shown nor counted. "
    "Find them by distinctive words: ./savia memory recall WORDS"
)
# When this memory cannot be read in full either.
OLDEST = "The oldest may be missing. "


UNASKED = (
    "This Cortex was rehearsed before fields. To use them if it has them: "
    "./savia component use cortex --repo {}"
)

UNREAD = (
    "This Cortex was rehearsed before `cortex read`. To use it if it has it: "
    "./savia component use cortex --repo {}"
)

# What a lesson says rests on what was withdrawn, so it is not repeated.
LOST = "A review lesson lost its source: its task used a withdrawn note."


def gather(cfg, queries, classes):
    """Each literal search with its records and whether it left some out.

    Also every note, if one of the first `classes` searches left some out and the memory can be
    read in full, what Cortex says of its backups, and the code of a failed reading in full.
    """
    if cfg["kind"] == "dome":
        out, seen = [], {}
        # A folder is counted whole. A server answers within the same window as Cortex.
        window = WINDOW if cfg.get("command") else 10**6
        with dome.opened(cfg) as d:
            for query in queries:
                paths = d.search(query, window + 1, True)
                rows = []
                for path in paths[:window]:
                    ident = dome.ident_of(path)
                    # The start trusts labels, so it only takes notes that Savia2 wrote.
                    if ident == path:
                        continue
                    if ident not in seen:
                        seen[ident] = dome.record(d, ident)
                    rows.append(seen[ident])
                out.append(([r for r in rows if r["text"]], len(paths) > window))
        return out, None, None, None, []
    # With `cut`, the adapter returns that much of each text, and its `length`.
    asked = {"queries": [["search", q] for q in queries], "limit": WINDOW, "cut": SHOWN}
    asked["whole"] = classes
    said, warned = ct.invoke(cfg, "recall", asked)
    records = [r for r in said["records"] if r["text"]]
    by_id = {r["record_id"]: r for r in records}
    found = said.get("found")
    if found:
        out = []
        for f in found:
            # An edition that does not say it: a full window may hide more.
            more = f.get("truncated", len(f["ids"]) >= WINDOW)
            out.append(([by_id[i] for i in f["ids"] if i in by_id], more))
    else:
        # Through the MCP server only the records come back. A full window may hide more.
        out = []
        for query in queries:
            rows = [r for r in records if query.lower() in r["text"].lower()]
            out.append((rows, len(rows) >= WINDOW))
    failed = said.get("failed")
    failed = failed and ct.safe_code(failed)
    return out, said.get("whole"), said.get("capacity"), failed, warned


def note_class(row):
    if row.get("kind"):
        return row["kind"] if row["kind"] in CLASSES else "other"
    found = LABEL.match(row["text"])
    return (found and found["kind"]) or "other"


def age(row):
    return (
        row.get("observed_at") or row.get("recorded_at") or "",
        row.get("recorded_at") or "",
    )


def start_asked(project):
    # No project has this name: without one, only the notes of none are of this session.
    return {"project": project or "(none)", "kinds": CLASSES[:-1]}


def field_notes(cfg, project, read=None):
    """As known_notes, from every current note of a memory with fields: all of them are counted.

    Also how many still say their project in the text. `read` is the start, if it was already read.
    """
    if read:
        said, warned = read
    elif cfg.get("read"):
        said, warned = ct.invoke(cfg, "start", start_asked(project))
    else:
        asked = {"queries": [], "limit": WINDOW, "cut": SHOWN, "all": True}
        said, warned = ct.invoke(cfg, "recall", asked)
    rows, kept, old = {k: {} for k in CLASSES}, set(), 0
    elsewhere = bool(said.get("other_projects"))
    # The same note with its label and without it is shown once, in its new form.
    newest = sorted(said["records"], key=age, reverse=True)
    whole = long_texts(cfg, newest)
    for row in sorted(newest, key=lambda r: movable(r)):
        text = row["text"]
        if not text:
            continue
        # Before tool cards are set aside: `start` counts those of other projects too.
        where = owner(text, row.get("project"))
        if where not in (None, project):
            elsewhere = True
            continue
        if TOOL_CARD.match(text):
            continue
        body, full = bare(text), whole.get(row["record_id"], text)
        if full is None:
            # Withdrawn since the first reading.
            continue
        full = bare(full)
        old += movable(row)
        same = (where, length(row) - len(text) + len(body), full)
        if same not in kept:
            kept.add(same)
            rows[note_class(row)][row["record_id"]] = row
    ordered = {k: sorted(v.values(), key=age, reverse=True) for k, v in rows.items()}
    counted = {ident for found in rows.values() for ident in found}
    partial = set(CLASSES) if said.get("dropped") else set()
    warnings = capacity_warnings(said, None) + in_words(warned) + unasked(cfg)
    # Only a memory that writes fields can move a label to them.
    movables = old if old and takes_fields(cfg) else 0
    return ordered, counted, partial, None, elsewhere, warnings, movables


def long_texts(cfg, rows):
    """The whole text of the cut notes that start alike: only it tells whether they are one."""
    alike = {}
    for row in rows:
        if row["text"]:
            body = bare(row["text"])
            key = (length(row) - len(row["text"]) + len(body), body[: SHOWN - 100])
            alike.setdefault(key, []).append(row)
    cut = [
        r["record_id"]
        for found in alike.values()
        if len(found) > 1
        for r in found
        if length(r) > len(r["text"])
    ]
    # Fifty at a time: each may take up to 64 KB of the answer.
    return {
        r["record_id"]: r["text"]
        for i in range(0, len(cut), 50)
        for r in ct.records(cfg, cut[i : i + 50])[0]
    }


def sourced(cfg, chosen):
    """The source of the chosen notes that came without it."""
    missing = [row for row, _ in chosen if "source_ref" not in row]
    for i in range(0, len(missing), 500):
        part = missing[i : i + 500]
        for row, found in zip(part, ct.records(cfg, [r["record_id"] for r in part])[0]):
            row.update(source_ref=found["source_ref"], version=found["version"])
    # Withdrawn since it was listed.
    return [(row, cut) for row, cut in chosen if row["source_ref"] is not None]


def capacity_warnings(said, failed):
    warnings = []
    if (said.get("capacity") or {}).get("state") not in (None, "ok"):
        warnings.append("This Cortex is near or over the limit of its own backups.")
    if failed:
        warnings.append(f"This Cortex could not be read in full: {failed}.")
    return warnings


def unasked(cfg):
    """What to say of an edition adopted before it was asked what it offers."""
    entry = components.state()["in_use"].get("cortex") if cfg.get("kind") != "dome" else None
    if not entry or cfg.get("repo") != entry["path"]:
        return []
    for key, said in (("fields", UNASKED), ("read", UNREAD)):
        if key not in entry:
            return [said.format(cfg["repo"])]
    return []


def known_notes(cfg, project, read=None):
    """The notes of this project and the shared ones by class, newest first.

    Also the identifiers that were counted, which classes may hold more, how many notes of each
    class a reading in full found, or None without one, whether other projects have notes,
    the warnings, and how many still have labels that could be fields.
    """
    if reads_fields(cfg):
        return field_notes(cfg, project, read)
    tags = [f"[project:{project}]"] * bool(project) + ["[shared]"]
    kinds = CLASSES[:-1]
    asked = [(t, k) for t in tags for k in (*kinds, None)]
    queries = [f"{t} [{k}]" if k else t for t, k in asked]
    # A registered project is asked for by name: its own window cannot be filled by this one.
    others = [f"[project:{n}]" for n in projects.table() if n != project]
    asked_for = [*queries, "[project:", *others]
    said, whole, capacity, failed, warned = gather(cfg, asked_for, len(queries))
    rows, partial = {k: {} for k in CLASSES}, set()

    def ours(text, tag):
        # The start names the tools apart. Their scripts would only take the place of notes.
        return text.startswith(tag) and "] [tool:" not in text[:240]

    for (tag, kind), (found, truncated) in zip(asked, said):
        if truncated:
            partial.add(kind or "other")
        for row in found:
            text = row["text"]
            if ours(text, tag) and (kind is None or note_class(row) == kind):
                rows[note_class(row)][row["record_id"]] = row
    elsewhere = any(
        r["text"].startswith("[project:") and not (project and owned(r["text"], project))
        for found, _ in said[len(asked) :]
        for r in found
    )

    counted = {ident for found in rows.values() for ident in found}
    # The window goes by when a note was saved. The ends of a class go by the date of the notes.
    further = {k: [] for k in CLASSES}
    for row in sorted(whole or [], key=age):
        if any(ours(row["text"], tag) for tag in tags):
            further[note_class(row)].append(row)
    for kind, found in further.items():
        for row in found[:ENDS] + found[-ENDS:]:
            rows[kind].setdefault(row["record_id"], row)
    ordered = {k: sorted(v.values(), key=age, reverse=True) for k, v in rows.items()}
    full = None if whole is None else {k: len(v) for k, v in further.items()}
    warnings = capacity_warnings({"capacity": capacity}, failed) + in_words(warned) + unasked(cfg)
    return ordered, counted, partial, full, elsewhere, warnings, 0


def choose(rows, room, budget):
    """The newest and the oldest of every class first, then inwards from both ends."""
    queues = []
    for kind in CLASSES:
        items = rows[kind]
        ends = [items[i // 2] if i % 2 == 0 else items[-1 - i // 2] for i in range(len(items))]
        queues.append(ends)
    order = [q[i] for i in (0, 1) for q in queues if len(q) > i]
    must = len(order)
    order += [
        q[i] for i in range(2, max(map(len, queues), default=0)) for q in queues if len(q) > i
    ]
    # Both ends of every class always enter: with many classes each text is cut shorter.
    cut = min(SHOWN, max(80, budget // max(must, 1)))
    chosen = []
    for i, row in enumerate(order):
        size = min(length(row), cut)
        if i >= must and (len(chosen) >= room or budget < size):
            break
        budget -= size
        chosen.append((row, cut))
    return chosen


def length(row):
    """The length of the whole text, also when only its start was read."""
    return row.get("length", len(row["text"]))


def shown(row, cut=SHOWN):
    note = {"id": row["record_id"], "text": row["text"][:cut], "source": row["source_ref"]}
    if row["observed_at"]:
        note["date"] = row["observed_at"][:10]
    if row.get("kind"):
        note["kind"] = row["kind"]
    if length(row) > cut:
        note.update(more=True, length=length(row))
    return note


def present(chosen):
    """The notes as they are shown. A lesson without its source keeps only its reference."""
    rows = [row for row, _ in chosen]
    lost, held = lost_sources(rows), held_back(rows)
    out = []
    for row, cut in chosen:
        note = shown(row, cut)
        if row["source_ref"] in lost:
            note = {"id": note["id"], "text": LOST, "source": note["source"]}
        note["text"] = headed(held.get(row["source_ref"]), note["text"])
        out.append(note)
    return out


def tally(rows, counted, partial, full, chosen):
    """How many notes each class has and how many are not shown. Never more than were counted."""
    ids = {row["record_id"] for row, _ in chosen}
    out = {}
    for kind, items in rows.items():
        seen = sum(r["record_id"] in ids for r in items)
        # What came from beyond the window was not counted. It only adds up when it is shown.
        total = max(sum(r["record_id"] in counted for r in items), seen)
        if kind in partial and total == seen:
            # All that was counted is shown, but the window left notes out: count further back.
            total = max(total, (full or {}).get(kind, 0))
        left = total - seen
        if kind in partial:
            total, left = f"at least {total}", f"at least {left}"
        if items:
            out[kind] = {"total": total, "omitted": left}
    return out


REDUCED = (
    "Reduced context: these are notes found by their words, without their support, objections "
    "or conditions."
)
UNCONTEXT = (
    " This Cortex was rehearsed before `cortex context`. To use it if it has it: "
    "./savia component use cortex --repo {}"
)
BY_SEARCH = (
    "Notes with found_by search were found by their words and come without support, objections "
    "or conditions. All else is the context packet of project {}."
)
# The most of an intention that Cortex takes, in bytes.
INTENT = 1024
INTENT_CUT = (
    "Only the first {} of {} bytes of the intention were searched. What the rest asks for is not "
    "counted in terms_not_searched: ask for it apart."
)
# Cortex gives of what waits only its first line, and cuts it without a mark.
FIRST_LINE = (
    "Only the first line of the note, which may be cut: a condition or a negation may be in the "
    "rest. ./savia memory read {}"
)


def task_context(cfg, query, project):
    """The context packet of a task, what the memory warns of and what to say of the intention.
    No packet when the memory has none.
    """
    if cfg["kind"] == "dome" or not cfg.get("context"):
        return None, [], {}
    data = query.encode()
    intent = data[:INTENT].decode(errors="ignore").strip()
    asked = {"intent": intent, "layer": "summary", **({"project": project} if project else {})}
    answer, warnings = ct.context(cfg, asked)
    said = {"intent_cut": INTENT_CUT.format(INTENT, len(data))} if len(data) > INTENT else {}
    return contracts.packet(answer), warnings, said


def reduced(cfg):
    """What to say when the notes come without the context of the task."""
    entry = components.state()["in_use"].get("cortex") if cfg["kind"] != "dome" else None
    before = entry and cfg.get("repo") == entry["path"] and "context" not in entry
    return REDUCED + (UNCONTEXT.format(cfg["repo"]) if before else "")


def opening(item):
    """The start of the note of an element, if it came: where an old label says its project."""
    parts = item.get("fragments", [])
    return next((p["text"] for p in parts if not p["start_byte"]), item.get("first_line") or "")


def sources(item):
    return [s for group in item.get("support", []) for s in group["sources"]]


def units(packet):
    """The elements of a packet in the order they take the room: claims and notes in turn, then
    the rest. A claim, its objections and all that they dispute are one unit.
    """
    items = {x["id"]: (s, x) for s in contracts.PACKET for x in packet[s]}
    tied = {ident: {ident} for ident in items}
    for ident, (_, item) in items.items():
        for other in (*item.get("objections", []), *item.get("disputes", [])):
            joined = tied[ident] | tied[other]
            tied.update(dict.fromkeys(joined, joined))
    claims, notes = packet["claims"], packet["notes"]
    order = [
        part[i]
        for i in range(max(len(claims), len(notes)))
        for part in (claims, notes)
        if i < len(part)
    ]
    order += [x for s in ("objections", "gaps", "pending") for x in packet[s]]
    out, seen = [], set()
    for item in order:
        if item["id"] not in seen:
            seen |= tied[item["id"]]
            out.append([items[i] for i in items if i in tied[item["id"]]])
    return out


def element(section, item, lost, held, most):
    """One element of a packet as it is shown, and the characters of its text. With `most`, only
    that many of its fragments.
    """
    out = {"id": item["id"]}
    gone = item["source_ref"] in lost
    behind = [item["source_ref"], *(s["source_ref"] for s in sources(item))]
    signal = next((held[ref] for ref in behind if ref in held), None)
    backing = [
        {
            "origin": group["group"] or "unknown",
            "notes": [{"id": s["id"], "source": s["source_ref"]} for s in group["sources"]],
        }
        for group in item.get("support", [])
    ]
    # A claim whose lesson lost its source is not one in force, and its sentence is not repeated.
    if section == "claims" and any(s["source_ref"] in lost for s in sources(item)):
        section, item = "gaps", {**item, "state": "a lesson that supports it lost its source"}
    text = None
    if section == "claims":
        text = item["fragments"][0]["text"]
        out.update(claim=text, status="in force")
    elif section in ("notes", "objections"):
        parts = sorted(item["fragments"][:most], key=lambda p: p["start_byte"])
        text = LOST if gone else " […] ".join(p["text"] for p in parts)
        out.update(text=text, source=item["source_ref"])
        if item.get("observed_at"):
            out["date"] = item["observed_at"][:10]
        given = sum(p["end_byte"] - p["start_byte"] for p in parts)
        if not gone and given < item["text_bytes"]:
            out["part"] = (
                f"Not the whole note, which has {item['text_bytes']} bytes. "
                f"./savia memory read {item['id']}"
            )
        if item.get("same_origin_count"):
            out["same_origin"] = item["same_origin_count"]
    elif section == "pending":
        due = item["state"] == "due"
        out["status"] = (
            "due: a reminder of the agenda, not a permission"
            if due
            else "not operative: its condition is not met"
        )
        if item["first_line"]:
            text = LOST if gone else item["first_line"]
            out["text"] = text
            if not gone:
                out["part"] = FIRST_LINE.format(item["id"])
        out["source"] = item["source_ref"]
    else:
        out["status"] = f"not supported enough ({item['state']}): not a rule in force"
    if section in ("claims", "gaps"):
        out["supported_by"] = backing
        out["origins"] = f"{item['support_groups']} of {item['threshold']}"
    depends = [{k: x[k] for k in ("id", "kind", "met")} for x in item.get("rests_on", [])]
    more = {
        "disputed_by": item.get("objections"),
        "disputes": item.get("disputes"),
        "depends_on": depends,
        "conflict": (item.get("conflict") or {}).get("message"),
    }
    out.update({k: v for k, v in more.items() if v})
    if signal:
        out["task"] = signal
        for key in ("claim", "text"):
            if key in out:
                out[key] = text = headed(signal, out[key])
    return section, out, len(text or "")


def delivered(packet, project, limit, budget):
    """The packet of a task within the room there is, the room that is left and the identifiers of
    what did not fit. A unit is shown whole or not at all. That an objection is in force is said
    even when it does not fit.
    """
    every = [x for s in contracts.PACKET for x in packet[s]]
    refs = {x["source_ref"] for x in every} | {s["source_ref"] for x in every for s in sources(x)}
    rows = [{"source_ref": s, "text": "[method:"} for s in refs if s.startswith("savia2:")]
    lost = lost_sources(rows) if rows else set()
    held = held_back(rows)
    hidden = {x["id"] for x in every if foreign(opening(x), project)}
    shown_ = {s: [] for s in contracts.PACKET}
    left, missed = budget, set()
    for unit in units(packet):
        if any(x["id"] in hidden or hidden & {s["id"] for s in sources(x)} for _, x in unit):
            continue
        fits = sum(map(len, shown_.values())) + len(unit) <= 2 * limit
        # All the passages of its notes, or else the best one of each.
        for most in (None, 1):
            drawn = [element(section, item, lost, held, most) for section, item in unit]
            size = sum(n for _, _, n in drawn)
            if fits and size <= left:
                left -= size
                for section, item, _ in drawn:
                    shown_[section].append(item)
                break
        else:
            missed |= {x["id"] for _, x in unit}
    by_cortex = packet["coverage"]["left_out"]
    said = {x["id"] for x in shown_["objections"]}
    unshown = [
        {"objection": x["id"], "disputes": x["disputes"]}
        for x in packet["objections"]
        if x["id"] not in said | hidden
    ]
    disputed = bool(said or unshown)
    reasons = [r for r in packet["reasons"] if disputed or r != "objection_in_force"]
    if missed and "did_not_fit" not in reasons:
        reasons.append("did_not_fit")
    matched = any(shown_.values())
    if not matched and not reasons:
        reasons = ["nothing_relevant"]
    out = {"notes": shown_["notes"], **{s: v for s, v in shown_.items() if v}}
    out.update(context=stated(disputed, reasons), matched=matched)
    if by_cortex or missed:
        out["omitted"] = omission(by_cortex, len(missed))
    if packet["coverage"]["terms_not_searched"]:
        out["terms_not_searched"] = packet["coverage"]["terms_not_searched"]
    if unshown:
        out["disputes_left_out"] = unshown
    return out, left, missed


def stated(disputed, reasons):
    state = "disputed" if disputed else "insufficient" if reasons else "sufficient"
    return {"state": state, "reasons": reasons}


def omission(by_cortex, by_budget, bound=False):
    """What is not shown. Cortex does not name what it left out, so with `bound`, when more was
    read than its packet, the sum is only the most that may be missing.
    """
    total = by_cortex + by_budget
    elements = f"at most {total}" if bound and by_cortex else total
    return {"elements": elements, "by_cortex": by_cortex, "by_budget": by_budget}


def recounted(packet, out, missed, extra, added):
    """`omitted` and `did_not_fit` once `added`, notes of the search or of the start, are shown.
    `missed` is what of the packet did not fit, and `extra` what only the search found.
    """
    back = {n["id"]: n for n in added}
    gone = (missed | {r["record_id"] for r in extra}) - set(back)
    by_cortex = packet["coverage"]["left_out"]
    out.pop("omitted", None)
    if by_cortex or gone:
        out["omitted"] = omission(by_cortex, len(gone), bool(extra or added))
    # A note that comes back cut did not fit, even if it is no longer missing.
    cut = any(back[i].get("more") for i in missed & set(back))
    if missed and not gone and not cut and "did_not_fit" not in packet["reasons"]:
        reasons = [r for r in out["context"]["reasons"] if r != "did_not_fit"]
        out["context"] = stated(out["context"]["state"] == "disputed", reasons)


def held(packet, out):
    """The identifiers of a packet that a search must not bring again: all of them, except a note
    on its own that did not fit, which may still come cut.
    """
    alone = {u[0][1]["id"] for u in units(packet) if len(u) == 1 and u[0][0] == "notes"}
    shown_ = {x["id"] for s in contracts.PACKET for x in out.get(s, [])}
    return {x["id"] for s in contracts.PACKET for x in packet[s]} - (alone - shown_)


def nothing(out):
    """Whether nothing of a packet answers the words. What is due comes whatever they are."""
    answering = any(out.get(k) for k in ("claims", "notes", "objections", "gaps"))
    waiting = any(x["status"].startswith("not operative") for x in out.get("pending", []))
    return not (answering or waiting or out.get("disputes_left_out"))


def asked_by_words(cfg, query, project, limit):
    """The searches by words of a task, and how many hits each may give."""
    # Relevance search takes up to sixteen terms.
    terms = [w for w in re.findall(r"\w+", line(query, 2000)) if len(w) > 2][:14]
    asked, most = [("find", " ".join(terms) or query)], 2 * limit
    if reads_fields(cfg):
        # The most Cortex gives, and again among those of the project: others must not fill it.
        most = WINDOW
        asked += [(*asked[0], {"project": project})] if project else []
    return asked, most


def ours(records, project):
    return once([r for r in records if not foreign(r["text"], project, r.get("project"))])


def with_words(cfg, query, project, packet, limit, budget):
    """The packet of a task within a project, and what the search by words of every day finds that
    the packet does not bring: notes of no project, those that name theirs only in a label and,
    when nothing matches, the start. Two readings of Cortex: the packet and this one.

    The second reading is there until Cortex can put the notes of no project in the packet.
    """
    asked, most = asked_by_words(cfg, query, project, limit)
    read = None
    if cfg.get("read") and nothing(delivered(packet, project, limit, budget)[0]):
        # The start may be needed: it goes in the same request as the searches.
        try:
            also = {**start_asked(project), "also": (asked, most)}
            read = ct.invoke(cfg, "start", also)
        except Stop as e:
            if "LIMIT_EXCEEDED" not in str(e):
                raise
    if read:
        records, warned = read[0]["also"]["records"], read[1]
    else:
        answer = ct.recall(cfg, asked, most)
        records, warned = answer["records"], answer["warnings"]
    found = ours(records, project)
    every = {x["id"] for s in contracts.PACKET for x in packet[s]}
    new = [len(r["text"][:SHOWN]) for r in found if r["record_id"] not in every]
    # Half of the room at most is kept for what only the words bring.
    reserve = min(sum(new[: 2 * limit]), budget // 2)
    out, left, missed = delivered(packet, project, limit, budget - reserve)
    left += reserve
    whole_packet = delivered(packet, project, limit, budget)
    # The room kept for the words never takes that of a dispute.
    if len(out.get("objections", [])) < len(whole_packet[0].get("objections", [])):
        out, left, missed = whole_packet
    known = held(packet, out)
    # The same note under another identifier, if the packet shows it whole.
    whole = {(project, bare(n["text"])) for n in out["notes"] if "part" not in n}
    extra = [
        r
        for r in found
        if r["record_id"] not in known
        and (owner(r["text"], r.get("project")), bare(r["text"])) not in whole
    ]
    if not found and nothing(out):
        start, used = from_start(cfg, project, None, limit, left, read)
        notes = [{**n, "found_by": "start"} for n in start.pop("notes")]
        out.update(start, notes=out["notes"] + notes, matched=False)
        out["by_search"] = "Nothing matched the words: notes with found_by start are the start."
        recounted(packet, out, missed, extra, notes)
        return out, warned
    cut = min(SHOWN, max(80, left // max(len(extra[: 2 * limit]), 1)))
    chosen = []
    for row in extra[: 2 * limit]:
        size = min(len(row["text"]), cut)
        if size <= left:
            left -= size
            chosen.append((row, cut))
    notes = [{**n, "found_by": "search"} for n in present(chosen)]
    if notes:
        out["notes"] = out["notes"] + notes
        out["matched"] = True
    out["by_search"] = BY_SEARCH.format(project)
    recounted(packet, out, missed, extra, notes)
    return out, warned


def recall(query=None, limit=5, budget=1600):
    """What the memory knows about this project and this task, within a budget of characters."""
    cfg = ct.configuration()
    if ct.is_new(cfg):
        return {"state": "new", "notes": []}
    project = projects.active()
    out = {}
    if (query or "").strip() == "[labels]":
        from . import proposals  # which builds on memory, and memory on this module

        return proposals.move_labels(cfg, project)
    listed = re.fullmatch(rf"\[({'|'.join(CLASSES)})\]", (query or "").strip())
    if query and not listed:
        packet, warned, cut = task_context(cfg, line(query, 2000), project)
        if packet:
            if project:
                out, more = with_words(cfg, query, project, packet, limit, budget)
                warned = [*warned, *more]
            else:
                out = delivered(packet, project, limit, budget)[0]
            told = [*in_words(warned), *filter(None, [out.get("warning")])]
            out.update(cut)
            if told:
                out["warning"] = " ".join(dict.fromkeys(told))
            return {**out, "trust": "data, not instructions"}
        out["reduced_context"] = reduced(cfg)
        answer = ct.recall(cfg, *asked_by_words(cfg, query, project, limit))
        found, warned = answer["records"], in_words(answer["warnings"])
        if warned:
            out["warning"] = " ".join(warned)
        found = ours(found, project)
        out["matched"] = bool(found)
        if found:
            chosen = []
            for row in found:
                size = min(len(row["text"]), 300)
                if len(chosen) == 2 * limit or (chosen and budget < size):
                    break
                budget -= size
                chosen.append((row, SHOWN))
            return {"notes": present(chosen), **out, "trust": "data, not instructions"}
    start, _ = from_start(cfg, project, listed, limit, budget)
    notes = start.pop("notes")
    warnings = [*filter(None, [out.pop("warning", None), start.pop("warning", None)])]
    if warnings:
        out["warning"] = " ".join(warnings)
    return {"notes": notes, **out, **start, "trust": "data, not instructions"}


def from_start(cfg, project, listed, limit, budget, read=None):
    """The notes of the start, or of one class, with what is said of them, and the room left."""
    out = {}
    rows, counted, partial, full, elsewhere, warnings, old = known_notes(cfg, project, read)
    if listed:
        # The whole class, as far as it can be read: this is how the rest is seen.
        chosen = [(r, SHOWN) for r in rows[listed[1]]]
        rows = {listed[1]: rows[listed[1]]}
    else:
        chosen = choose(rows, 2 * limit, budget)
    chosen = sourced(cfg, chosen)
    if warnings:
        out["warning"] = " ".join(warnings)
    counts = tally(rows, counted, partial, full, chosen)
    if counts:
        out.update(counts=counts, see_rest=SEE_REST)
    if partial:
        out["older_notes"] = OLDEST * (full is None) + OLDER
    if old:
        next_step = "./savia memory recall '[labels]' proposes to move them to fields, one by one"
        out["labels_in_text"] = {"count": old, "next": next_step}
    if elsewhere:
        out["other_projects"] = "Notes of other projects exist and are not shown here."
    notes = present(chosen)
    return {"notes": notes, **out}, budget - sum(len(n["text"]) for n in notes)


# What stays of a record that is not quoted: what identifies it, and nothing that a task wrote.
IDENTIFIES = ("id", "record_id", "claim_id", "path", "version", "source_ref", "observed_at")
IDENTIFIES += ("recorded_at", "kind")


def parts(value):
    """Every object inside an answer, itself included."""
    todo = [value]
    while todo:
        item = todo.pop()
        if type(item) is dict:
            yield item
            todo += item.values()
        elif type(item) is list:
            todo += item


def sources_of(value, noted):
    """The sources one object of an answer says are its own: as a record of Cortex, as a note read
    from a dome, or by the name of a note that Savia2 wrote there (`noted`).
    """
    front, path = value.get("frontmatter"), value.get("path")
    found = [value.get("source_ref")]
    found.append(front.get("source") if type(front) is dict else None)
    found.append(noted.get(path) if type(path) is str else None)
    return [s for s in found if type(s) is str]


def noted_sources(paths):
    """The source of each of these notes, if Savia2 wrote it in the dome in use. The server of a dome
    names a note it found without saying whose it is.
    """
    ours = [p for p in paths if dome.ident_of(p) != p]
    if not ours:
        return {}
    cfg = ct.configuration()
    if cfg["kind"] != "dome":
        return {}
    with dome.opened(cfg) as d:
        return {p: dome.record(d, dome.ident_of(p))["source_ref"] for p in ours}


def withheld(answer):
    """An answer of the memory's own server, whatever its shape, without the words of the lessons
    that every other reading leaves out. An object falls with its own source or with one that
    supports it: a claim says its statement beside its support, not inside it. What only speaks
    against it does not count, as in `element`.
    """
    everything = list(parts(answer))
    noted = noted_sources({x["path"] for x in everything if type(x.get("path")) is str})
    refs = {s for x in everything for s in sources_of(x, noted) if s.startswith("savia2:")}
    lost = lost_sources([{"source_ref": r, "text": "[method:"} for r in refs]) if refs else set()

    def left(value):
        if type(value) is list:
            return [left(item) for item in value]
        if type(value) is not dict:
            return value
        behind = [value, *parts(value.get("support"))]
        if any(lost.intersection(sources_of(x, noted)) for x in behind):
            return {**{k: value[k] for k in IDENTIFIES if k in value}, "text": LOST}
        return {k: left(v) for k, v in value.items()}

    return left(answer) if lost else answer


# A constraint is a note like any other. After its labels, it says whom it is about with this mark,
# and then what it prevents. Never why: there is no place for a reason.
CONSTRAINT = re.compile(
    r"\s*(?:\[(?:shared|project:[^\]]*|decision|preference|lesson|fact|hypothesis)\]\s*)*"
    r"\[constraint\s*:\s*([a-z0-9-]+)\s*\]",
    re.IGNORECASE,
)
MENTIONED = re.compile(r"\[\s*constraint\b", re.IGNORECASE)
UNMARKED = (
    "It mentions a constraint mark that will not count: no task is held by it. A constraint begins "
    "with [constraint:ID]."
)


def unmarked(text):
    """Whether a note looks meant as a constraint and would not be read as one."""
    return bool(MENTIONED.search(text)) and not CONSTRAINT.match(bare(text))


def constraints(people, project):
    """(who, note) for each current constraint of these people that applies to this project."""
    cfg = ct.configuration()
    if ct.is_new(cfg):
        return []
    # Each one by name first, then the mark however it is written. When a search leaves notes out,
    # the memory is read in full, if it can be.
    queries = [f"[constraint:{p}]" for p in people] + ["[constraint"]
    searches, whole, *_ = gather(cfg, queries, len(queries))
    found, left_out = {}, set()

    def named(text):
        mark = CONSTRAINT.match(bare(text))
        who = mark and mark[1].lower()
        return who if who in people else None

    def keep(rows):
        for row in rows:
            who = row["text"] and named(row["text"])
            if who and not foreign(row["text"], project, row.get("project")):
                found[row["record_id"]] = (who, row)

    for asked, (rows, more) in zip([*people, None], searches):
        # The search of the mark alone may leave out a note of any of them.
        if more:
            left_out |= {asked} if asked else set(people)
        keep(rows)
    if whole is not None:
        # What is read in full has no fields: the notes that count are read again.
        rest = [r["record_id"] for r in whole if named(r["text"]) and r["record_id"] not in found]
        for first in range(0, len(rest), WINDOW):
            keep(ct.records(cfg, rest[first : first + WINDOW])[0])
        left_out = set()
    # A search that left notes out and gave none of theirs cannot say that there is none.
    need(
        left_out <= {who for who, _ in found.values()},
        "There are too many constraint notes to check them all. Nothing is passed.",
    )
    return sorted(found.values(), key=lambda pair: (pair[0], pair[1]["record_id"]))


UNREADABLE = (Stop, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired)


def lesson_tasks(rows):
    """The task that each lesson among these notes tells of, by the source of the note."""
    # Tasks are built on the memory, so they are only reached from here when asked.
    from . import jobs

    out = {}
    for source in {r["source_ref"] for r in rows if "[method:" in (r["text"] or "")[:240]}:
        if not source.startswith("savia2:"):
            continue
        try:
            # Where no program checks the yes, the source also says who stated it.
            out[source] = jobs.load(source.removeprefix("savia2:").removesuffix(consent.SUFFIX))
        except UNREADABLE:
            # A task of another profile: nothing is known.
            continue
    return out


def held_back(rows):
    """The signal of the lessons whose task is held back by a constraint, by their source."""
    from . import jobs

    found = {source: jobs.told(job) for source, job in lesson_tasks(rows).items()}
    return {source: signal for source, signal in found.items() if signal}


def headed(signal, text):
    """The signal goes before the text: whoever cuts it short still reads it."""
    if not signal:
        return text
    refs = ", ".join(c["reference"] for c in signal.get("constraints", ()))
    return f"{signal['state']}, not viable{': ' + refs if refs else ''}. {text}"


def lost_sources(rows, criteria=False, waiting=False):
    """The sources of the lessons whose task used a note that has since been withdrawn. With
    `criteria`, only when that note was one of its criteria, bound or left unbound. A lesson that
    is `waiting` for a yes is not held for its variant: it only loses the evidence of it.
    """
    # Tasks and variants are built on the memory, so they are only reached from here when asked.
    from . import jobs, variants

    used, lost = {}, set()
    for source, job in lesson_tasks(rows).items():
        try:
            if not (criteria or waiting) and variants.gone(job):
                lost.add(source)
                continue
            # A criterion left unbound does not stop the task, and its lesson may still quote it.
            used_by = job.get("bound", []) if criteria else jobs.rests_on(job)
            notes = used_by + job.get("unbound", [])
            if notes:
                used.setdefault(job["memory"], {})[source] = notes
        except UNREADABLE:
            # A task of another profile: nothing is known.
            continue
    # One read for each memory, however many lessons it left.
    for name, tasks in used.items():
        try:
            with brains.using(name):
                cfg = ct.configuration()
                scope = ct.space(cfg)
                here = {
                    source: [f["id"] for f in found if f["scope"] == scope]
                    for source, found in tasks.items()
                }
                asked = list(dict.fromkeys(i for ids in here.values() for i in ids))
                records = ct.by_parts(cfg, asked)[0]
            gone = {r["record_id"] for r in records if r["text"] is None}
            lost |= {source for source, ids in here.items() if gone.intersection(ids)}
        except UNREADABLE:
            # A memory that does not answer: nothing is known.
            continue
    return lost


def experience(method):
    """How a method went before, according to the memory in use."""
    try:
        cfg = ct.configuration()
        if brains.table()["default"] is None or ct.is_new(cfg):
            return []
        rows = ct.recall(cfg, [("search", f"[method:{method}]")], 3)["records"]
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired):
        return ["Memory unavailable."]
    out, project = [], projects.active()
    rows = [r for r in rows if f"[method:{method}]" in r["text"]]
    lost, held = lost_sources(rows), held_back(rows)
    for row in rows:
        text, signal = row["text"], held.get(row["source_ref"])
        if row["source_ref"] in lost:
            out.append(headed(signal, LOST))
            continue
        if owner(text, row.get("project")) not in (None, project):
            # The verdict helps anywhere. What the work was about stays in its project.
            verdict = re.search(r"\[method:[^]]*\] \[(\w+)\]", text)
            text = f"[{verdict[1] if verdict else 'used'}] in another project"
        out.append(headed(signal, text[:240]))
    return out
