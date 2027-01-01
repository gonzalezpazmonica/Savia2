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
# How long a reading counts. Nothing read within it is left out: a criterion dropped in silence would
# not stop the task when it changes.
HOURS = 24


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
            rows = record()
        except Damaged:
            file.rename(file.with_suffix(".damaged"))
            rows = []
        again = {(r["id"], r["memory"], r["project"]) for r in new}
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
    """The criteria read lately that still stand, and how many of them do not."""
    try:
        rows = record()
    except Damaged:
        raise Stop(
            "The record of what was read is damaged. Read the memory again, or give "
            "--decided-by none."
        ) from None
    here = (brains.current(), projects.active())
    return criteria([r["id"] for r in rows if (r["memory"], r["project"]) == here and recent(r)])


def criteria(ids):
    """Which of these notes are criteria that still stand, and how many of them are gone."""
    if not ids:
        return [], 0
    found, gone = [], 0
    for row in ct.by_parts(ct.configuration(), list(ids))[0]:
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

    `given` holds references from that view, or "none". `sources` are the direct references: a
    criterion among them is bound, read before or not.
    """
    none = list(given) == ["none"]
    need(none or "none" not in given, "Give --decided-by none alone.")
    direct = criteria(sources)[0]
    if none:
        return direct, None
    found, gone = candidates()
    need(
        set(given) <= {c["ref"] for c in found},
        "That reference is not among what was read. Create without --decided-by to see the list.",
    )
    unsaid = gone or any(c["id"] not in sources for c in found)
    if not given and unsaid:
        return None, preview(found, gone)
    return direct + [c for c in found if c["ref"] in given and c["id"] not in sources], None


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
