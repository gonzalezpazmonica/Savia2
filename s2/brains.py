"""Which memory is in use: a Cortex or a dome, by default or for one project."""

from contextlib import contextmanager

from . import projects
from .base import home, lock, name, need, read, save

_chosen = []


def table():
    data = read(home() / "memory.json", keys=("default", "brains"))
    if data:
        return data
    old = read(home() / "cortex.json")
    if old and old.get("local") is False:
        # Connection made with 0.2.
        need({"scope_file", "database", "read_only"} <= set(old), "Incomplete Cortex profile.")
        keep = ("dir", "scope_file", "database", "scope", "keys", "read_only")
        entry = {"kind": "cortex", **{k: old[k] for k in keep}}
        return {"default": "main", "brains": {"main": entry}}
    if old is not None:
        need(old.get("local") is True, "Incomplete Cortex profile.")
    if old or (home() / "cortex/.created").exists():
        return {"default": "main", "brains": {"main": {"kind": "own"}}}
    return {"default": None, "brains": {}}


def current():
    if _chosen:
        return _chosen[-1]
    return projects.memory_of(projects.active()) or table()["default"] or "main"


@contextmanager
def using(brain):
    _chosen.append(brain)
    try:
        yield
    finally:
        _chosen.pop()


def entry(brain):
    """Without any choice yet, the memory is your own local space."""
    found = table()["brains"].get(brain)
    if found is None:
        need(brain == "main", "Unknown memory. See ./savia memory list.")
        return {"kind": "own"}
    return found


def put(brain, value, default=False):
    name(brain)
    with lock():
        data = table()
        data["brains"][brain] = value
        if default or data["default"] is None:
            data["default"] = brain
        save(home() / "memory.json", data)


def use(brain):
    with lock():
        data = table()
        need(brain in data["brains"], "Unknown memory. See ./savia memory list.")
        data["default"] = brain
        save(home() / "memory.json", data)
    return listing()


def remove(brain):
    with lock():
        data = table()
        need(brain in data["brains"], "Unknown memory. See ./savia memory list.")
        need(brain != data["default"], "It is the default. Choose another one first.")
        busy = [p for p, v in projects.table().items() if v["memory"] == brain]
        need(not busy, "A project uses it. Give the project another memory first.")
        del data["brains"][brain]
        save(home() / "memory.json", data)
    return {**listing(), "note": "Only the connection was removed. The content is untouched."}


def listing():
    data = table()
    return {
        "default": data["default"],
        "in_use": current(),
        "memories": {
            k: {
                "kind": v["kind"],
                "mode": "read_only" if v.get("read_only") else "manage",
                "projects": [p for p, w in projects.table().items() if w["memory"] == k],
            }
            for k, v in data["brains"].items()
        },
    }
