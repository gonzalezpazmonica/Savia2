"""Projects: several repositories under one name, and the memory each one uses.

Nothing is written inside the repositories.
"""

import os
import shutil
import sys
from pathlib import Path

from .base import ROOT, Damaged, home, lock, name, need, read, save


def table():
    data = read(home() / "projects.json", {})
    if not all(type(v) is dict and {"repos", "memory"} <= set(v) for v in data.values()):
        raise Damaged("The private file projects.json is damaged. Run ./savia setup.")
    return data


def active():
    """The project named by the person, or the one that holds the current folder."""
    known = table()
    chosen = os.environ.get("SAVIA2_PROJECT")
    if chosen:
        need(chosen in known, "Unknown project. See ./savia project list.")
        return chosen
    return at(Path.cwd())


def at(folder):
    known, here = table(), Path(folder).resolve()
    owners = [
        (len(r), p) for p, v in known.items() for r in v["repos"] if here.is_relative_to(Path(r))
    ]
    return max(owners)[1] if owners else None


def memory_of(project):
    return table().get(project, {}).get("memory") if project else None


def add(project, repos, memory=None):
    """Create a project, or add repositories to it."""
    name(project)
    found = [Path(r).expanduser().resolve() for r in repos]
    need(all(p.is_dir() for p in found), "A repository folder does not exist.")
    need(ROOT not in found, "Savia2 is the harness, not one of your projects.")
    if memory:
        from . import brains

        need(memory in brains.table()["brains"], "Unknown memory. See ./savia memory list.")
    with lock():
        data = table()
        entry = data.setdefault(project, {"repos": [], "memory": None})
        entry["repos"] = list(dict.fromkeys(entry["repos"] + [str(p) for p in found]))
        entry["memory"] = memory or entry["memory"]
        save(home() / "projects.json", data)
    return {"project": project, **entry}


def remove(project):
    with lock():
        data = table()
        need(data.pop(project, None), "Unknown project.")
        save(home() / "projects.json", data)
    return {"removed": project, "note": "Its repositories and its memory are untouched."}


def open_client(project, extra):
    """Start Claude Code here with access to every repository of the project."""
    if os.environ.get("CLAUDECODE"):
        need(False, "Open the client from another terminal, outside a Claude session.")
    cli = shutil.which("claude")
    need(cli, "Claude Code is not in PATH. In other clients, start here and use --project.")
    project = project or active()
    command = [cli]
    if project:
        need(project in table(), "Unknown project. See ./savia project list.")
        os.environ["SAVIA2_PROJECT"] = project
        repos = [r for r in table()[project]["repos"] if Path(r).is_dir()]
        command += [x for r in repos for x in ("--add-dir", r)]
    sys.stdout.flush()
    os.chdir(ROOT)
    os.execv(cli, command + extra)
