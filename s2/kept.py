"""Tools of your own: a small script that solved something once and solves it again for free.

The person approves it when it is kept. The copy that runs is the one that was rehearsed, by
digest. The memory holds it too, so another computer or another client can recover it.
"""

import contextlib
import json
import os
import re
import signal
import subprocess
import tempfile
from pathlib import Path

from . import brains, brief, memory, projects
from . import transport as ct
from .base import (
    Damaged,
    Stop,
    home,
    line,
    lock,
    name,
    need,
    private,
    read,
    save,
    sha,
    utc,
)

LIMIT = 32768
SECONDS = 300
FIELDS = ("name", "does", "script", "digest", "changes", "sample", "project")
# The rest of the environment, with its secrets, stays out of the tool.
PASS = (
    "HOME PATH TMPDIR USER LOGNAME XDG_CONFIG_HOME XDG_CACHE_HOME XDG_DATA_HOME DOTNET_ROOT "
    "JAVA_HOME VIRTUAL_ENV HTTPS_PROXY https_proxy NO_PROXY no_proxy SSL_CERT_FILE SSL_CERT_DIR"
).split()


def folder(project):
    # A project cannot be called like this, because names have no underscore.
    return private(home() / "tools" / (project or "_shared"))


def table(project=None):
    """Tools in reach: those of the project and the shared ones. The project's own win."""
    found = {}
    for where in (None, project) if project else (None,):
        for p in sorted(folder(where).glob("*.json")):
            try:
                found[p.stem] = load(p)
            except Damaged:
                continue
    return found


def load(path):
    rec = read(path, keys=FIELDS)
    whole = type(rec["script"]) is str and sha(rec["script"].encode()) == rec["digest"]
    if not whole or rec["name"] != path.stem:
        raise Damaged(f"The tool {path.stem} was altered. Keep it again after reviewing it.")
    return rec


def get(ident, project):
    for where in (project, None) if project else (None,):
        path = folder(where) / (name(ident) + ".json")
        if path.exists():
            return load(path)
    raise Stop("No such tool here. See ./savia tool list.")


def place(project, asked=None):
    """Where a tool works: the repository you are in, the one you name or the first one."""
    here = Path(asked or Path.cwd()).expanduser().resolve()
    need(here.is_dir(), "That folder does not exist.")
    if project is None:
        return here
    repos = [Path(r) for r in projects.table()[project]["repos"]]
    if any(here.is_relative_to(r) for r in repos):
        return here
    need(not asked, "That folder does not belong to the project.")
    found = [r for r in repos if r.is_dir()]
    need(found, "The repositories of the project are not here.")
    return found[0]


def execute(rec, args, where, extra=b""):
    """(exit code, output). Same language, same time zone and same order of hashes every time."""
    env = {k: os.environ[k] for k in PASS if k in os.environ}
    env.update(LC_ALL="C.UTF-8", TZ="UTC", PYTHONHASHSEED="0", NO_COLOR="1")
    with tempfile.TemporaryDirectory(prefix="savia2-") as d:
        path = Path(d) / rec["name"]
        path.write_text(rec["script"], encoding="utf-8")
        # Through its interpreter, because the temporary folder may forbid running files.
        first = rec["script"].split("\n", 1)[0][2:].split()
        with tempfile.TemporaryFile() as out:
            done = subprocess.Popen(
                [*first, str(path), *args],
                stdin=subprocess.PIPE,
                stdout=out,
                stderr=subprocess.STDOUT,
                cwd=where,
                env=env,
                start_new_session=True,
            )
            try:
                done.communicate(extra, timeout=SECONDS)
            finally:
                # What it left running goes with it, whether it ended or not.
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(done.pid, signal.SIGKILL)
                done.wait()
            size = out.seek(0, 2)
            out.seek(max(0, size - brief.MOST))
            return done.returncode, out.read()


def state_of(where):
    """A cheap witness of whether a read-only tool wrote in the repository."""
    try:
        done = subprocess.run(
            ["git", "-C", str(where), "status", "--porcelain=v1", "-uall"],
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return sha(done.stdout) if done.returncode == 0 else None


def rehearse(rec, where):
    """Twice with the sample: a tool that answers two things to one question is not a tool."""
    before = state_of(where)
    first = execute(rec, rec["sample"], where)
    again = execute(rec, rec["sample"], where)
    need(
        first[0] == 0,
        "It fails with its sample: " + brief.condense(first[1].decode("utf-8", "replace"), 300)[0],
    )
    need(first == again, "It gave two different answers to the same sample. It is not kept.")
    need(state_of(where) == before, "It changed the repository. Keep it with --changes.")
    return sha(first[1])


def keep(ident, file, does, sample=(), shared=False, changes=False, where=None):
    project = None if shared else projects.active()
    data = Path(file).expanduser().read_bytes()
    need(len(data) <= LIMIT, "A tool takes up to 32 KB. Keep a project script in its repository.")
    script = data.decode("utf-8")
    need(
        re.match(r"#!/(usr/)?(local/)?bin/[\w./+-]+( [^\n]{1,80})?\n", script),
        "The first line must name its interpreter, such as #!/usr/bin/env python3.",
    )
    rec = {
        "name": name(ident),
        "does": line(does, 160).replace("\n", " "),
        "script": script,
        "digest": sha(script.encode()),
        "changes": bool(changes),
        "sample": [line(a, 300) for a in sample],
        "project": project,
    }
    need(len(rec["sample"]) <= 10, "Up to ten arguments in the sample.")
    return settle(rec, where)


def settle(rec, where=None):
    """Rehearse, keep here and keep in memory."""
    ident, project = rec["name"], rec["project"]
    proof = None
    if not rec["changes"]:
        proof = rehearse(rec, place(project, where))
    with lock():
        path = folder(project) / (ident + ".json")
        save(path, {**rec, "proof": proof, "kept": utc()})
    done = remember(rec)
    return {
        "tool": ident,
        "project": project,
        "digest": rec["digest"],
        "rehearsed": proof is not None,
        "in_memory": "saved" if done.get("verified") else "waiting",
        "use": usage(rec),
    }


def usage(rec):
    tail = " --write" if rec["changes"] else ""
    return f"./savia tool use {rec['name']}{tail}" + (" -- ARGS" if rec["sample"] else "")


def mark(project, ident=""):
    return memory.label("", None, project, f" [tool:{ident}").rstrip()


def notes(project, ident=None):
    """What the memory holds, newest first."""
    asked = mark(project, ident + "]" if ident else "")
    cfg = ct.configuration()
    if brains.table()["default"] is None or ct.is_new(cfg):
        return []
    rows = ct.recall(cfg, [("search", asked)], 20)["records"]
    rows = [r for r in rows if r["text"].startswith(asked)]
    return sorted(rows, key=lambda r: r["observed_at"] or "", reverse=True)


def remember(rec):
    ident, project = rec["name"], rec["project"]
    card = json.dumps({k: rec[k] for k in FIELDS if k != "project"})
    text = f"{mark(project, ident + ']')} {rec['does']}\n{card}"
    note = {"text": text, "source": "savia2:tool"}
    try:
        old = notes(project, ident)
        if old and old[0]["text"] == text:
            return {"verified": True}
        if old:
            return memory.change([note], old[0]["record_id"], old[0]["version"], "Newer edition")
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired):
        pass  # the outbox takes care of it
    return memory.remember([note], project)


def elsewhere(project):
    """Tools the memory has and this computer does not. They do not run until they are recovered."""
    here, out = table(project), {}
    for where in (project, None) if project else (None,):
        for row in notes(where):
            found = re.match(r"\[[^]]+\] \[tool:([a-z0-9-]+)\] ([^\n]*)", row["text"])
            if found and found[1] not in here:
                out.setdefault(found[1], found[2])
    return out


def recovered(ident, project):
    name(ident)
    for where in (project, None) if project else (None,):
        for row in notes(where, ident)[:1]:
            card = json.loads(row["text"].split("\n", 1)[1])
            need(
                type(card) is dict
                and set(card) == set(FIELDS) - {"project"}
                and card["name"] == ident
                and type(card["script"]) is str
                and type(card["sample"]) is list
                and all(type(a) is str for a in card["sample"])
                and type(card["changes"]) is bool
                and sha(card["script"].encode()) == card["digest"],
                "That note does not hold a whole tool.",
            )
            return {**card, "project": where}
    raise Stop("The memory has no such tool.")


def recover(ident, digest=None, where=None):
    """First show it. It is kept here only with the digest of what was shown."""
    rec = recovered(ident, projects.active())
    if digest is None:
        return {
            **{k: rec[k] for k in ("name", "does", "changes", "sample", "digest")},
            "script_without_authority": rec["script"],
            "next": f"./savia tool recover {ident} --digest {rec['digest']}",
        }
    need(rec["digest"] == digest, "It is not the edition that was shown.")
    return settle(rec, where)


def use(ident, args=(), write=False, where=None, extra=b""):
    project = projects.active()
    rec = get(ident, project)
    need(write or not rec["changes"], "This tool changes things. Add --write if you may.")
    code, raw = execute(rec, list(args), place(rec["project"] or project, where), extra)
    brief.count("tool", name=ident)
    return {"tool": ident, "passed": code == 0, "exit": code, **brief.report(raw)}


def show(ident):
    return get(ident, projects.active())


def listing():
    project = projects.active()
    out = {
        "tools": [
            {"name": r["name"], "does": r["does"], "project": r["project"], "use": usage(r)}
            for r in table(project).values()
        ]
    }
    try:
        away = elsewhere(project)
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired):
        return {**out, "in_memory": "unavailable"}
    if away:
        out["in_memory"] = [{"name": k, "does": v} for k, v in away.items()]
    return out


def drop(ident, reason):
    project = projects.active()
    line(reason, 300)
    rec = get(ident, project)
    with lock():
        (folder(rec["project"]) / (ident + ".json")).unlink()
    try:
        for row in notes(rec["project"], ident):
            memory.change([], row["record_id"], row["version"], reason)
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired):
        return {"dropped": ident, "in_memory": "still there. Withdraw it when the memory answers."}
    return {"dropped": ident}
