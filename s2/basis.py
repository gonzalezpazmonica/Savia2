"""What a task rests on: the preferences and decisions read just before it was made.

Reading a note and creating a mandate are separate commands. This joins them: what `how`,
`memory recall` and `memory read` show is noted by identifier, never by its text, and `task create`
asks which of it decided the choice. Only preferences and decisions: a fact is not a criterion.
Being bound gives a note no authority; the task only stops when it changes.
"""

from datetime import datetime, timedelta

from . import brains, projects
from . import transport as ct
from .base import Damaged, Stop, encode, home, lock, need, read, save, sha, utc
from .recall import bare, note_class, owner

FILE = "consulted.json"
CRITERIA = ("preference", "decision")
# How long a reading counts, and how many criteria are remembered.
HOURS = 24
MOST = 20


def noted(notes):
    """Remember which criteria were just shown."""
    ids = [n["id"] for n in notes if n.get("text") and note_class(n) in CRITERIA]
    if not ids:
        return
    here = {"memory": brains.current(), "project": projects.active()}
    new = [{"id": i, **here, "at": utc()} for i in dict.fromkeys(ids)]
    with lock():
        file = home() / FILE
        try:
            rows = read(file) or []
        except Damaged:
            file.rename(file.with_suffix(".damaged"))
            rows = []
        again = [(r["id"], r["memory"], r["project"]) for r in new]
        rows = [r for r in rows if (r["id"], r["memory"], r["project"]) not in again]
        save(file, (rows + new)[-10 * MOST :])


def candidates():
    """The criteria read lately that still stand, and how many of them do not."""
    try:
        rows = read(home() / FILE) or []
    except Damaged:
        raise Stop(
            "The record of what was read is damaged. Read the memory again, or give "
            "--decided-by none."
        ) from None
    since = datetime.fromisoformat(utc()) - timedelta(hours=HOURS)
    here = (brains.current(), projects.active())
    ids = [
        r["id"]
        for r in rows
        if (r["memory"], r["project"]) == here and datetime.fromisoformat(r["at"]) >= since
    ][-MOST:]
    if not ids:
        return [], 0
    found, gone = [], 0
    for row in ct.records(ct.configuration(), ids)[0]:
        if row["text"] is None:
            gone += 1
        elif note_class(row) in CRITERIA:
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

    `given` holds references from that view, or "none". `sources` are the direct references.
    """
    none = list(given) == ["none"]
    need(none or "none" not in given, "Give --decided-by none alone.")
    if none and not sources:
        return [], None
    found, gone = candidates()
    refs = {c["ref"] for c in found}
    need(
        none or set(given) <= refs,
        "That reference is not among what was read. Create without --decided-by to see the list.",
    )
    unsaid = gone or any(c["id"] not in sources for c in found)
    if not given and unsaid:
        return None, preview(found, gone)
    return [c for c in found if c["ref"] in given or c["id"] in sources], None


def preview(found, gone):
    out = {
        "created": False,
        "would_bind": [{k: v for k, v in c.items() if k != "id"} for c in found],
        "next": "Show these to the person. Create again with --decided-by REF for each one that "
        "decided the choice, or --decided-by none if none did. Facts are never bound.",
    }
    if gone:
        out["changed_since_read"] = gone
        out["next"] = "A criterion read before has changed: read the memory again. " + out["next"]
    return out
