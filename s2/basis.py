"""What a task rests on: the preferences and decisions read just before it was made.

Reading a note and creating a mandate are separate commands. This joins them: what `how`,
`memory recall` and `memory read` show is noted by identifier, never by its text, and `task create`
asks which of it decided the choice. Only preferences and decisions: a fact is not a criterion, and
neither is the note of a variant or of a tool.
Being bound gives a note no authority; the task only stops when it changes.
"""

from datetime import datetime, timedelta

from . import brains, memory, projects
from . import transport as ct
from .base import Damaged, Stop, encode, home, lock, need, read, save, sha, utc
from .recall import bare, note_class, owner

FILE = "consulted.json"
CRITERIA = ("preference", "decision")
# How the notes that say which tool to use begin: they are decisions, and decide no choice.
CARDS = ("[tool:", "[variant:")
# How long a reading counts. Nothing read within it is left out: a criterion dropped in silence would
# not stop the task when it changes.
HOURS = 24


def consulted(answer):
    """Note as read what an answer of `recall`, or what is shown of one, tells. This is the one
    place that says which notes that is: the notes, the objections and what waits, and those behind
    each claim. What lacks support is not stated, and a dispute left out says no words.
    """
    shown = [n for part in ("notes", "objections", "pending") for n in answer.get(part, [])]
    behind = [
        note["id"]
        for claim in answer.get("claims", [])
        for origin in claim["supported_by"]
        for note in origin["notes"]
    ]
    noted(shown, packet="context" in answer, behind=behind)


def noted(notes, packet=False, behind=()):
    """Remember which criteria were just shown.

    A context `packet` does not say the class of its notes. One without it is noted as unsure, and
    its class is asked when a task is made: a recall does not read the memory once more for it. The
    notes `behind` a claim are told by identifier, and are unsure in the same way.
    """
    sure = {}
    for n in notes:
        if not n.get("text") or bare(n["text"]).startswith(CARDS):
            continue
        if note_class(n) in CRITERIA:
            sure[n["id"]] = True
        elif packet and "found_by" not in n and not n.get("kind") and note_class(n) == "other":
            sure.setdefault(n["id"], False)
    for ident in behind:
        sure.setdefault(ident, False)
    here = {"memory": brains.current(), "project": projects.active()}
    new = [
        {"id": i, **here, "at": utc(), **({} if s else {"unsure": True})} for i, s in sure.items()
    ]
    with lock():
        file = home() / FILE
        try:
            rows = record()
        except Damaged:
            if not new:
                # It stays to be told until there is something to put in its place.
                return
            file.rename(file.with_suffix(".damaged"))
            rows = []
        # A change already told ends with the next reading of that memory.
        read_again = [r for r in rows if r.get("told") and here.items() <= r.items()]
        if not new and not read_again:
            return
        rows = [r for r in rows if r not in read_again]
        again = {(r["id"], r["memory"], r["project"]) for r in new}
        # One known to be a criterion stays so.
        known = {(r["id"], r["memory"], r["project"]) for r in rows if not r.get("unsure")}
        for r in new:
            if (r["id"], r["memory"], r["project"]) in known:
                r.pop("unsure", None)
        rows = [r for r in rows if (r["id"], r["memory"], r["project"]) not in again]
        save(file, [r for r in rows if recent(r)] + new)


def record():
    """The rows of what was read. Anything else in that file means it is damaged."""
    rows = read(home() / FILE, default=[])
    try:
        for row in rows:
            need(type(row["id"]) is str and type(row["memory"]) is str, "Unexpected content.")
            need(row["project"] is None or type(row["project"]) is str, "Unexpected content.")
            need(datetime.fromisoformat(row["at"]).tzinfo, "Unexpected content.")
        need(type(rows) is list, "Unexpected content.")
    except (KeyError, TypeError, ValueError, Stop):
        raise Damaged("The record of what was read is damaged.") from None
    return rows


def recent(row):
    since = datetime.fromisoformat(utc()) - timedelta(hours=HOURS)
    return datetime.fromisoformat(row["at"]) >= since


def candidates():
    """The criteria read lately that still stand, those that do not, and whether none of the latter
    is known to have been a criterion.
    """
    try:
        rows = record()
    except Damaged:
        raise Stop(
            "The record of what was read is damaged. Read the memory again, or give "
            "--decided-by none."
        ) from None
    here = (brains.current(), projects.active())
    mine = [r for r in rows if (r["memory"], r["project"]) == here and recent(r)]
    found, gone = criteria([r["id"] for r in mine])
    if gone:
        # The lock is already taken: this is reached only from the creation of a task.
        for row in mine:
            row["told"] = row["id"] in gone
        save(home() / FILE, rows)
    unsure = all(r.get("unsure") for r in mine if r["id"] in gone)
    return found, gone, unsure


def criteria(ids):
    """Which of these notes are criteria that still stand, and which of them are gone."""
    if not ids:
        return [], []
    found, gone = [], []
    for row in ct.by_parts(ct.configuration(), list(ids))[0]:
        if row["text"] is None:
            gone.append(row["record_id"])
        elif note_class(row) in CRITERIA and not bare(row["text"]).startswith(CARDS):
            ident, version = row["record_id"], row["version"]
            found.append(
                {
                    "ref": "r" + sha(encode([ident, version]))[:8],
                    "id": ident,
                    "version": version,
                    "class": note_class(row),
                    "applies_to": owner(row["text"], row.get("project")) or "all",
                    "text": bare(row["text"])[:200],
                }
            )
    return found, gone


def decide(given, sources):
    """The criteria to bind and, if the person has to say first, what to show instead of a task.

    `given` holds references from that view, or "none". `sources` are the direct references: a
    criterion among them is bound, read before or not. The criteria come back in the order in
    which they take the room of a mandate: those among the sources, then as `given`.
    """
    none = list(given) == ["none"]
    need(none or "none" not in given, "Give --decided-by none alone.")
    direct = criteria(sources)[0]
    if none:
        return direct, None
    found, gone, unsure = candidates()
    need(
        set(given) <= {c["ref"] for c in found},
        "That reference is not among what was read. Create without --decided-by to see the list.",
    )
    unsaid = gone or any(c["id"] not in sources for c in found)
    if not given and unsaid:
        return None, preview(found, gone, sources, unsure)
    by_ref = {c["ref"]: c for c in found}
    named = [by_ref[r] for r in dict.fromkeys(given) if r != "none"]
    return direct + [c for c in named if c["id"] not in sources], None


def split(chosen, sources):
    """The criteria a mandate can carry and those it cannot, in the order of `decide`.

    A source already has its place among the references, so a criterion given as one is always in.
    """
    extra = [c for c in chosen if c["id"] not in sources]
    left = extra[memory.REFERENCES - len(sources) :]
    return [c for c in chosen if c not in left], left


def preview(found, gone, sources, unsure=False):
    out = {
        "created": False,
        "would_bind": [{k: v for k, v in c.items() if k != "id"} for c in found],
        "next": "Show these to the person. Create again with --decided-by REF for each one that "
        "decided the choice, or --decided-by none if none did. Facts are never bound.",
    }
    left = split(found, sources)[1]
    if left:
        out["left_unbound"] = {
            "count": len(left),
            "refs": [c["ref"] for c in left],
            "ids": [c["id"] for c in left],
        }
        room = memory.REFERENCES - len(sources)
        named = (
            f"the first {room} you name are bound, in your order, and the rest stay unbound"
            if room
            else "--source leaves no room, so none you name is bound"
        )
        out["next"] += (
            f" A mandate carries {memory.REFERENCES} references at most, --source included: "
            f"{named}. left_unbound is what stays out if all decided, named as listed."
        )
    if gone:
        out["changed_since_read"] = len(gone)
        what = (
            "A note read before, which may be a criterion," if unsure else "A criterion read before"
        )
        out["next"] = f"{what} has changed: read the memory again. " + out["next"]
    return out
