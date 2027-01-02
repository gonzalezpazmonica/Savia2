"""The memory in use. Cortex writes through its CLI. It is read through `cortex read` where it is
offered, and if not through an adapter or its MCP server.

A dome answers the same operations in dome.py.
"""

import os
import re
import shlex
import shutil
import sqlite3
import subprocess
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path

from . import brains, components, dome, mcp
from .base import (
    ROOT,
    Damaged,
    Refused,
    Stop,
    encode,
    home,
    lock,
    need,
    parse,
    private,
    read,
    save,
    sha,
    utc,
)

ENGINE = components.BUILTIN
LOCAL = ROOT / "tools" / "local-read.mjs"
NODE_OPTS = ["--experimental-strip-types", "--disable-warning=ExperimentalWarning"]
OWN = {"principal": "savia2-local", "namespace": "personal"}
WRITES = ("batch", "init", "export")
# Codes that mean "not like this", rather than "not now".
FINAL = set(
    "INVALID_INPUT WITHDRAWN_BEFORE NOT_FOUND STALE_VERSION CONFLICT ALREADY_REVOKED".split()
)
READS = ("get", "search", "find", "recall")
# What only a Cortex with `cortex read` or with its tool gives. `history` is never read unasked.
MORE = ("start", "history")
# The limits of one request of `cortex read`, and the largest `start` it gives.
MOST_STEPS, MOST_ROWS, MOST_IDS, PAGE, START_BYTES = 32, 2000, 500, 500, 4 * 1024 * 1024
# How many notes are asked for at once when there may be any number of them.
PART = 50
# A database smaller than this cannot be near the limit of a backup: 80 % of 4096 records or of
# 8 MiB. Each record takes more than 160 bytes of it.
SMALL = 512 * 1024
# Where a Cortex looks for the default memory of the person. Only these are passed on to ask it.
LOCATED = ("CORTEX_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "CORTEX_STATE_DIR")


def node():
    exe = shutil.which("node")
    need(exe, "Node.js 22.16+ with SQLite FTS5 is missing. Cortex needs it; a dome does not.")
    return [str(Path(exe).resolve()), *NODE_OPTS]


def verify_builtin():
    for row in (ENGINE / "SHA256SUMS").read_text().splitlines():
        pin, path = row.split("  ", 1)
        need(
            sha((ENGINE / path).read_bytes()) == pin,
            "Built-in Cortex modified. Check where it comes from.",
        )


def engine():
    entry = components.ready("cortex")
    if entry:
        gains = {k: True for k in ("history", "where", "context") if entry.get(k)}
        read = entry.get("read", False)
        return {"repo": entry["path"], "mcp": entry["mcp"], "read": read, **gains}
    verify_builtin()
    return {"repo": str(ENGINE), "mcp": False}


def on_trial(using):
    """The engine of a rehearsal or a copy. If it is the one in use, its copies keep the history."""
    entry = components.state()["in_use"].get("cortex") or {}
    same = entry.get("path") == using["repo"] and bool(entry.get("history"))
    return {**using, "history": True} if same else using


# The default memory of the person, one for all of their programs. Cortex says where it is, and only
# its installer creates it. Savia2 is one more program that uses it.

SHARED = "every connected program can read all of it, so it is for work data only"
NOT_OURS = (
    "This memory is the default one of the person, and every connected program uses it. Savia2 does "
    "not copy it, recover it or set it aside. Do it with Cortex itself: `cortex export --default` "
    "and `cortex restore --default`."
)
NOT_SAID = "This Cortex does not say where the default memory of the person is."
LOST_DEFAULT = (
    "The default Cortex of the person, in {}, lost its database, and its withdrawal ledger is still "
    "there. Put the database back or recover it with `cortex restore --default`."
)


def surroundings():
    """The environment to ask where the default memory is: it depends on the one of the person."""
    given = {k: os.environ[k] for k in LOCATED if os.environ.get(k)}
    return {"HOME": str(Path.home()), "PATH": os.defpath, "LANG": "C.UTF-8", **given}


def where(using=None, seconds=18):
    """Where the default memory is, or None if this edition does not say it. It only looks."""
    using = using or engine()
    if not using.get("where"):
        return None
    repo = using["repo"]
    proc = subprocess.run(
        [*node(), str(Path(repo) / "src/cli.ts"), "where"],
        capture_output=True,
        env=surroundings(),
        cwd=repo,
        timeout=seconds,
    )
    if proc.returncode:
        fail(*said(proc.stderr)[:2])
    found = parse(proc.stdout)
    parts = ("identity", "database", "ledger", "mirror", "key")
    wrong = "Incompatible Cortex answer to `cortex where`."
    need(
        type(found) is dict
        and {"exists", "home"} <= set(found)
        and all(type(found.get(k)) is dict and {"path", "exists"} <= set(found[k]) for k in parts),
        wrong,
    )
    files = {k: Path(found[k]["path"]) for k in parts}
    need(all(p.is_absolute() for p in files.values()), wrong)
    there = found["exists"] is True
    return {
        "exists": there,
        # A ledger without its database is a memory that lost it, not the lack of one.
        "lost": not there and (found["ledger"]["exists"] or found["mirror"]["exists"]) is True,
        "home": found["home"],
        "scope_file": str(files["identity"]),
        "database": str(files["database"]),
        "keys": str(files["key"].parent),
    }


def default_database():
    """The database of the default memory, there or not, or None if this edition does not say it.

    Every command needs it and asking is another start of Node, so the answer is kept with the
    edition in use: a new edition, or another place to look in, is asked again.
    """
    asked = sha(encode(surroundings()))
    kept = (components.state()["in_use"].get("cortex") or {}).get("default") or {}
    if kept.get("asked") == asked:
        return kept["database"]
    found = where(None, 8)
    if not found:
        return None
    answer = {"asked": asked, "database": str(Path(found["database"]).resolve())}

    def keep(data):
        if data["in_use"].get("cortex"):
            data["in_use"]["cortex"]["default"] = answer

    components.update_state(keep)
    return answer["database"]


def is_shared(entry):
    """Whether a connection is to the default memory, also if it was made before asking for it."""
    if entry["kind"] != "cortex":
        return False
    if entry.get("shared"):
        return True
    try:
        return default_database() == entry["database"]
    except (Stop, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return False


def is_default(entry, *editions):
    """Whether a Cortex folder is the default memory, or None if no edition here can tell. The
    editions are asked in order, and nothing of what they say is kept.
    """
    if entry.get("shared"):
        return True
    for using in filter(None, editions):
        try:
            found = where(using, 8)
            if found:
                return str(Path(found["database"]).resolve()) == entry["database"]
        except (Stop, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            continue
    return None


# While the engine changes, what is decided beforehand for each Cortex folder: True keeps it apart.
DECIDED = {}


@contextmanager
def decided(verdicts):
    DECIDED.update(verdicts)
    try:
        yield
    finally:
        DECIDED.clear()


def only_ours():
    """Copies and recoveries are for the Cortex that Savia2 keeps, or one that only it was given."""
    need(not is_shared(brains.entry(brains.current())), NOT_OURS)


def installer(repo, found):
    """The command of Cortex that creates the default memory."""
    names = ["--principal", "person", "--namespace", OWN["namespace"]]
    # One with an identity already has its names.
    names = [] if Path(found["scope_file"]).exists() else names
    return ["bash", str(Path(repo) / "scripts/install_local.sh"), *names]


def create_default():
    """Create the default memory with the installer of Cortex. Only when the person chose it."""
    found = where()
    need(found, NOT_SAID)
    need(not found["lost"], LOST_DEFAULT.format(found["home"]))
    if found["exists"]:
        return
    repo = engine()["repo"]
    cmd = installer(repo, found)
    typed = shlex.join(cmd)
    # Without its packages, the installer would download them.
    need(
        (Path(repo) / "node_modules").is_dir(),
        f"This Cortex lacks its packages, and downloading them is up to you. Run `{typed}` and "
        "then ./savia setup memory default.",
    )
    path = os.pathsep.join([str(Path(node()[0]).parent), os.defpath])
    proc = subprocess.run(
        cmd, capture_output=True, env={**surroundings(), "PATH": path}, cwd=repo, timeout=90
    )
    need(proc.returncode == 0, f"Cortex did not create the memory. To see why: `{typed}`.")


def attach_shared():
    """The default memory, with an identity of Savia2 in the same space: so each note says which
    program saved it. No file of that memory changes.
    """
    found = where()
    need(found, NOT_SAID)
    need(not found["lost"], LOST_DEFAULT.format(found["home"]))
    need(found["exists"], "There is no default memory yet. Create it with ./savia setup.")
    theirs = parse(Path(found["scope_file"]).read_bytes())
    need(type(theirs) is dict and "namespace" in theirs, "Its scope.json is not an identity.")
    mine = private(home() / "shared" / "scope.json")
    save(mine, {**theirs, "principal": OWN["principal"]})
    return attach_cortex(False, scope_file=mine, database=found["database"], keys=found["keys"])


def joining(cfg, found, repo):
    """The command of Cortex that says what joining this memory to the default one would do."""
    to = [found[k] for k in ("scope_file", "database", "keys")]
    asked = ["node", "--experimental-strip-types", "scripts/join_stores.ts", "summary"]
    asked += ["--to", *to, "--from", *paths(cfg), cfg["keys"]]
    return f"cd {shlex.quote(str(repo))} && {shlex.join(asked)}"


def attach(name, kind, default=False, readonly=False, **where):
    """Connect a memory by name. It is read once before it is recorded."""
    if kind == "own":
        entry = {"kind": "own"}
    elif kind == "dome":
        entry = attach_dome(readonly, **where)
    elif kind == "shared":
        entry = attach_shared()
    else:
        entry = attach_cortex(readonly, **where)
    if is_shared(entry) or kind == "shared":
        entry["shared"] = True
    out = status(settle(name, entry))
    left = left_behind(name) if entry.get("shared") else {}
    brains.put(name, entry, default)
    return {"memory": name, **out, **left}


def left_behind(name):
    """What to say of the memory that had this name: its notes do not come on their own."""
    try:
        former = brains.table()["brains"].get(name)
        if not former or former["kind"] == "dome" or is_shared(former):
            return {}
        cfg, found = settle(name, former), where()
        if is_new(cfg):
            return {}
        out = {"left_as_it_was": f"{cfg['dir']}. Its notes are not here until you join them."}
        return {**out, "join": joining(cfg, found, engine()["repo"]), "then": JOIN}
    except (Stop, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return {}


JOIN = (
    "That command only reads. The steps that join them are in docs/guides/join-stores.md of Cortex. "
    "Savia2 does not run them."
)


def attach_dome(readonly, path=None, command=None, dome_name=None):
    need(path or command, "Give the folder of the dome or the command of its server.")
    if path:
        path = Path(path).expanduser().resolve()
        need(path.is_dir() and not path.is_relative_to(ROOT), "Choose a folder outside Savia2.")
        path = str(path)
    if command:
        exe = shutil.which(command[0])
        need(exe, "The command of the dome server is not in PATH.")
        command = [exe, *command[1:]]
    kind = {"kind": "dome", "path": path, "command": command, "dome": dome_name}
    return {**kind, "read_only": readonly}


def attach_cortex(readonly, directory=None, scope_file=None, database=None, keys=None):
    if database or scope_file:
        need(
            database and scope_file and not directory,
            "Give scope and database together, without --home.",
        )
        directory = Path(database).expanduser().resolve().parent
    d = Path(directory).expanduser().resolve()
    need(not d.is_relative_to(ROOT), "The store must be outside Git.")
    scope = Path(scope_file).expanduser().resolve() if scope_file else d / "scope.json"
    db = Path(database).expanduser().resolve() if database else d / "cortex.sqlite"
    need(
        scope.is_file() and db.is_file() and not scope.is_relative_to(ROOT),
        "An external scope and an existing database are required.",
    )
    xdg = Path(os.environ.get("XDG_STATE_HOME", ""))
    default = (xdg if xdg.is_absolute() else Path.home() / ".local/state") / "savia-cortex"
    if (d / ".created").is_file():
        # A space created by Savia2. Version 0.1 called this folder "estado".
        default = d / "estado" if (d / "estado").is_dir() else d / "state"
    keys = Path(keys or os.environ.get("CORTEX_STATE_DIR") or default).expanduser().resolve()
    need(not keys.is_relative_to(ROOT), "The key folder must be outside the project.")
    return {
        "kind": "cortex",
        "dir": str(d),
        "scope_file": str(scope),
        "database": str(db),
        "scope": sha(scope.read_bytes()),
        "keys": str(keys),
        "read_only": readonly,
    }


def configuration(name=None, using=None):
    """The memory in use, checked. `using` replaces the engine, for rehearsals and copies."""
    name = name or brains.current()
    return settle(name, brains.entry(name), using)


def settle(name, entry, using=None):
    if entry["kind"] == "dome":
        return {**entry, "name": name, "local": False, "scope": entry["dome"] or ""}
    if entry["kind"] == "own":
        return own(name, using)
    cfg = {**entry, "name": name, "local": False, **(on_trial(using) if using else engine())}
    if DECIDED[name] if name in DECIDED else is_shared(entry):
        cfg["shared"] = True
        # An engine that is not in use yet neither writes nor copies what others use.
        cfg["read_only"] = cfg["read_only"] or bool(using)
    s, db = map(Path, paths(cfg))
    need(
        all(p.resolve() == p and p.is_file() for p in (s, db))
        and sha(s.read_bytes()) == cfg["scope"],
        "The Cortex database or identity is missing or has changed. Connect it again.",
    )
    need(not db.is_relative_to(ROOT), "Memory location not allowed.")
    return cfg


def own(name, using=None, check=True):
    d = private(home() / "cortex" if name == "main" else home() / "brains" / name)
    cfg = {
        "kind": "own",
        "name": name,
        "dir": str(d),
        "local": True,
        "read_only": False,
        "keys": str(d / "state"),
        "scope": sha(encode(OWN)),
        **(on_trial(using) if using else engine()),
    }
    if not check:
        return cfg
    s, db = map(Path, paths(cfg))
    created = (d / ".created").exists()
    need(
        not d.is_symlink() and (not d.exists() or d.stat().st_mode & 0o077 == 0),
        "Check the permissions of the local space.",
    )
    try:
        scope = read(s)
        if scope is not None and (type(scope) is not dict or set(scope) != set(OWN)):
            raise Damaged("The local scope is damaged.")
        need(scope in (None, OWN) and not s.is_symlink(), "The local scope has changed.")
    except Damaged:
        s.rename(s.with_name(f"scope.{sha(utc().encode())[:6]}.damaged"))
        scope = None
    if scope is None and (db.exists() or created):
        # The identity of this space never changes, so it can be written again.
        save(s, OWN)
    need(db.exists() or not created, "The local database is missing. " + advice("DATABASE_MISSING"))
    need(not db.is_symlink(), "Memory location not allowed.")
    return cfg


def synthetic(folder, repo):
    d = str(folder)
    base = {"kind": "own", "local": True, "read_only": False, "mcp": False, "scope": ""}
    return {**base, "dir": d, "keys": d + "/state", "repo": repo}


def environment(cfg):
    env = {
        "HOME": str(Path.home()),
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "CORTEX_MCP_DEADLINE_MS": "5000",
        "CORTEX_MCP_WORK_CAP": "100000",
    }
    if cfg.get("keys"):
        env["CORTEX_STATE_DIR"] = cfg["keys"]
    return env


def paths(cfg):
    if cfg["kind"] == "dome":
        return ["", cfg["path"] or " ".join(cfg["command"])]
    d = Path(cfg["dir"])
    return [
        cfg.get("scope_file", str(d / "scope.json")),
        cfg.get("database", str(d / "cortex.sqlite")),
    ]


def space(cfg):
    return sha(encode([paths(cfg)[1], cfg["scope"]]))


def is_new(cfg):
    return cfg["local"] and not Path(paths(cfg)[1]).exists()


def safe_code(raw):
    return (
        raw
        if isinstance(raw, str) and re.fullmatch(r"[A-Z][A-Z_0-9]{1,63}", raw)
        else "UNAVAILABLE"
    )


# Only the Cortex that Savia2 keeps has a restore of its own. Restoring always costs something.
RESTORE = {
    True: "./savia memory restore recovers the latest copy.",
    False: "Recover it from a copy with the procedure of that Cortex.",
}
LOST = " What was saved after that copy is lost."
# withdrawal.key holds one key per line, and each may be the only copy: no advice writes over it.
KEY_REPAIR = (
    "Bring withdrawal.key back to use in the state folder of Cortex: chmod 600 if others can open "
    "it. If its content is bad, set it aside, put a good copy back, and repeat it."
)
KEY_ADD = (
    "Bring back the other key: add its line to withdrawal.key in the state folder of Cortex, "
    "keeping the lines it has, and repeat it."
)
LEDGER_BACK = "Put the current withdrawal ledger back beside the database, and repeat it."
# What a person can do about the codes and reasons that need them. `{restore}` costs data.
ADVICE = {
    "DATABASE_BUSY": "The database is busy. Repeat it in a moment.",
    "DATABASE_DAMAGED": "The database is damaged. {restore}",
    "DATABASE_MISSING": "The database file is not there. Put it back. If it is gone: {restore}",
    "DATABASE_EMPTIED": "The database file is empty. Put it back. If it is gone: {restore}",
    "DATABASE_NEWER": "A newer Cortex wrote this database. Use that edition; nothing is damaged.",
    "DATABASE_OPEN_TO_OTHERS": "Others can write the database. Check it and chmod 600.",
    "RESTORE_IN_PROGRESS": "A restore is running. Repeat it when it ends.",
    "WITHDRAWAL_KEY_MISSING": "Put withdrawal.key back in the state folder of Cortex.",
    "WITHDRAWAL_KEY_UNREADABLE": KEY_REPAIR,
    "WITHDRAWAL_KEY_CHANGED": KEY_ADD,
    "WITHDRAWAL_LEDGER_MISSING": LEDGER_BACK,
    "WITHDRAWAL_LEDGER_UNREADABLE": LEDGER_BACK,
    "WITHDRAWAL_LEDGER_STALE": LEDGER_BACK,
    "LIMIT_EXCEEDED": "Over the limit of Cortex. See ./savia memory status.",
    "IDENTITY_EXPIRED": "Its identity has expired. Renew scope.json and connect it again.",
}
# Codes that say that something failed, not why.
VAGUE = ("UNAVAILABLE", "ERR_SQLITE_ERROR")
UNKNOWN = "The cause is not known. Repeat it; if it goes on, see ./savia doctor."


def advice(reason, cfg=None):
    own = cfg is None or cfg["kind"] == "own"
    text = ADVICE[reason]
    return text.format(restore=RESTORE[own] + LOST) if "{restore}" in text else text


def diagnose(cfg):
    """Why the database cannot be used, when Cortex does not say. Nothing is written."""
    db = Path(paths(cfg)[1])
    try:
        pid = int(Path(f"{db}.restore-lock").read_text())
        if pid > 0:
            os.kill(pid, 0)
            return "RESTORE_IN_PROGRESS"
    except (OSError, ValueError, OverflowError):
        pass
    try:
        if not db.exists():
            return "DATABASE_MISSING"
        if not db.stat().st_size and Path(f"{db}.withdrawn").exists():
            return "DATABASE_EMPTIED"
        with closing(connect(db, "ro")) as con:
            found = con.execute("PRAGMA quick_check(1)").fetchone()[0]
            if found != "ok":
                # "unable to validate" means that the check could not run, not that data is bad.
                return None if found.startswith("unable to") else "DATABASE_DAMAGED"
            if not cfg["read_only"]:
                # A writer lets others read. Ask for the turn to write, and give it back unused.
                # The reader stays open: the last to close would checkpoint a write-ahead log.
                with closing(connect(db, "rw")) as writer:
                    writer.execute("BEGIN IMMEDIATE")
                    writer.execute("ROLLBACK")
    except sqlite3.Error as e:
        said = str(e)
        if "locked" in said or "busy" in said:
            return "DATABASE_BUSY"
        if "malformed" in said or "not a database" in said:
            return "DATABASE_DAMAGED"
    except OSError:
        pass
    return None


def connect(db, mode):
    uri = f"{db.as_uri()}?mode={mode}"
    return sqlite3.connect(uri, uri=True, timeout=0.5, isolation_level=None)


def fail(raw, detail=None, cfg=None):
    """Stop with the code, the reason if it is known, and advice. Nothing else is repeated."""
    code = safe_code(raw)
    # Cortex explains a reason as "REASON: text". Only a reason listed above is used.
    head = detail.split(":", 1)[0] if isinstance(detail, str) else None
    reason = head if head in ADVICE else code if code in ADVICE else None
    if reason is None and code in VAGUE and not detail and cfg:
        reason = diagnose(cfg)
    text = f"Cortex · {code}" + (f" · {reason}" if reason not in (None, code) else "")
    if reason:
        text += f". {advice(reason, cfg)}"
    elif code in VAGUE:
        text += f". {UNKNOWN}"
    raise (Refused if code in FINAL else Stop)(text)


def reported(value):
    """The code and detail of a failed MCP call: a bare code, "CODE: detail" or JSON.

    A server may add what to do on a line of its own: only the first says what failed.
    """
    if isinstance(value, str):
        try:
            value = parse(value)
        except (ValueError, RecursionError, Stop):
            code, _, detail = value.partition("\n")[0].partition(":")
            return code, detail.strip()
    if isinstance(value, dict):
        return value.get("error", value.get("code")), value.get("detail")
    return None, None


def invoke(cfg, op, args):
    need(op in (*READS, *MORE, "init", "status", "batch", "export"), "Operation not enabled.")
    if op in WRITES:
        need(not cfg["read_only"], "Read-only profile.")
    if op == "init":
        need(cfg["local"], "Only the own space can be initialised.")
    if op == "export":
        need(not cfg.get("shared"), NOT_OURS)
        if cfg.get("history"):
            # Without asking for it, a copy leaves out what the notes said before.
            args = {**args, "history": True}
    if op == "history":
        return history(cfg, args)
    if cfg["kind"] == "dome":
        need(op != "start", "Operation not enabled.")
        return dome.invoke(cfg, op, args), []
    if cfg.get("read"):
        if op == "start":
            return start(cfg, args)
        found = public(cfg, op, args) if op in READS else None
        if found:
            return found
    need(op != "start", "Operation not enabled.")
    if cfg["mcp"] and op in READS:
        return through_mcp(cfg, op, args)
    src = Path(cfg["repo"]) / "src"
    if op in READS:
        cmd = [str(LOCAL), str(src), *paths(cfg), op]
    else:
        # Any command that is not `status` creates the database if it is not there.
        cmd = [str(src / "cli.ts"), "search" if op == "init" else op, *paths(cfg)]
        args = {"query": "init", "limit": 1} if op == "init" else args
    return run(cfg, cmd, args)


def context(cfg, asked):
    """The context of a task, as `cortex context` writes it. None when this Cortex does not know
    the command. Any other failure stops: nothing else is read instead.
    """
    cmd = [str(Path(cfg["repo"]) / "src/cli.ts"), "context", *paths(cfg), "--json"]
    return run(cfg, cmd, asked, optional=True)


def run(cfg, cmd, args, most=12 * 1024 * 1024, optional=False):
    """One command of Cortex: what it answered and its warnings.

    With `optional`, None for a command that it does not know: it only answers how it is used.
    """
    src = Path(cfg["repo"]) / "src"
    proc = subprocess.run(
        node() + cmd,
        input=encode(args),
        capture_output=True,
        env=environment(cfg),
        cwd=src.parent,
        timeout=18,
    )
    if optional and proc.returncode == 2 and proc.stderr.startswith(b"Usage:"):
        return None, []
    error, detail, warnings = said(proc.stderr)
    if proc.returncode:
        fail(error, detail, cfg)
    need(len(proc.stdout) < most, "Unexpected Cortex output.")
    return parse(proc.stdout), warnings


def read_steps(cfg, steps):
    """One request of `cortex read`: the answer of each step, all from one snapshot."""
    cmd = [str(Path(cfg["repo"]) / "src/cli.ts"), "read", *paths(cfg)]
    out, warnings = run(cfg, cmd, {"schema_version": 1, "steps": steps})
    given = out.get("steps") if type(out) is dict else None
    need(
        type(given) is list
        and [s.get("op") if type(s) is dict else None for s in given] == [s["op"] for s in steps],
        "Incompatible Cortex answer to `cortex read`.",
    )
    told = [safe_code(w.get("warning")) for w in out.get("warnings", [])]
    return out["steps"], list(dict.fromkeys([*warnings, *told]))


def note(row, keys):
    """A record as Savia2 reads it: the fields asked, and kind and project only when it has them."""
    return {
        **{k: row[k] for k in keys},
        **{k: row[k] for k in ("kind", "project") if row.get(k)},
    }


SEEN = ("record_id", "version", "source_ref", "observed_at")
CURRENT = (*SEEN, "recorded_at", "text")


def public(cfg, op, args):
    """`get`, `search`, `find` and `recall` through `cortex read`, answered as the adapter does.

    None for what it does not give: a withdrawn note with its version, the export, what was
    withdrawn, or more in one request than it takes. The adapter or the server answers that.
    """
    try:
        if op == "get":
            if not args or len(args) > MOST_IDS:
                return None
            ids = [a["record_id"] for a in args]
            (step,), warnings = read_steps(cfg, [{"op": "get", "record_ids": ids}])
            states = {r["status"] for r in step["records"]}
            if "not_found" in states:
                fail("NOT_FOUND", cfg=cfg)
            if states != {"current"}:
                return None
            return [dict(note(r, CURRENT), withdrawn_at=None) for r in step["records"]], warnings
        if op in ("search", "find"):
            (step,), warnings = read_steps(cfg, [{"op": op, **args}])
            hits = [
                {k: v for k, v in h.items() if k not in ("kind", "project", "text")}
                for h in step["hits"]
            ]
            return {**{k: v for k, v in step.items() if k != "op"}, "hits": hits}, warnings
        if set(args) != {"queries", "limit"}:
            return None
        queries, limit = args["queries"], args["limit"]
        if not queries or len(queries) > MOST_STEPS or len(queries) * limit > MOST_ROWS:
            return None
        steps = searches(queries, limit)
        need(all(s["op"] in ("search", "find") for s in steps), "Operation not enabled.")
        answers, warnings = read_steps(cfg, steps)
    except Stop as e:
        if "LIMIT_EXCEEDED" in str(e):
            return None
        raise
    return gathered(answers), warnings


def gathered(answers):
    """What several searches of `cortex read` found, as the adapter gives it."""
    records = {}
    for step in answers:
        for hit in step["hits"]:
            records[hit["record_id"]] = dict(note(hit, (*SEEN, "text")), withdrawn_at=None)
    found = [
        {"ids": [h["record_id"] for h in s["hits"]], "truncated": s["truncated"]} for s in answers
    ]
    return {"records": list(records.values()), "found": found}


def searches(queries, limit):
    """The steps of `cortex read` for several searches, each with its text."""
    return [
        {"op": q[0], "query": q[1], "limit": limit, "text": True, **(q[2] if len(q) > 2 else {})}
        for q in queries
    ]


def standing(cfg, idents):
    """How each note is, as `cortex read` says it: what replaced it and what it replaced."""
    (step,), _ = read_steps(cfg, [{"op": "get", "record_ids": list(idents)}])
    return step["records"]


def texts(cfg, idents):
    """Every text that each of these notes has now or had before, by note."""
    steps, _ = read_steps(cfg, [{"op": "history", "record_id": i} for i in idents])
    return {i: [v["text"] for v in s["versions"] if v["text"]] for i, s in zip(idents, steps)}


def told_by(me, row):
    """The source of a note and, if another program saved it in the shared memory, which one and by
    which door it came in. That is what the program declared. `me` is None in any other memory.
    """
    if me is None or row.get("principal") == me:
        return row["source_ref"]
    who = row.get("principal") or "unknown"
    return f"{row['source_ref']} · saved by {who}, door: {row.get('entered_via') or 'unknown'}"


def start(cfg, args):
    """Every current note of a project and of none, by the `start` step, and the state of backups.

    The sources come from the first page of `list`; a note further on arrives without one, except
    in the shared memory, where every note says who saved it.

    With `also`, searches and their limit, they go in the same request and come back in `also`.
    """
    step = {
        "op": "start",
        "project": args["project"],
        "kinds": list(args["kinds"]),
        "max_bytes": START_BYTES,
        "all": True,
    }
    db = Path(paths(cfg)[1])
    size = sum(f.stat().st_size for f in (db, Path(f"{db}-wal")) if f.exists())
    with ThreadPoolExecutor(1) as aside:
        # The state of the backups is another command, and another start of Node: only for a
        # database that can be near its limit, and asked meanwhile.
        backups = aside.submit(invoke, cfg, "status", {}) if size >= SMALL else None
        queries, limit = args.get("also", ((), 0))
        found = searches(queries, limit)
        answers, warnings = read_steps(cfg, [*found, step, {"op": "list", "limit": PAGE}])
        *found, first, listed = answers
        notes, rest = list(first["notes"]), first["rest"]
        while rest:
            (page,), _ = read_steps(cfg, [rest])
            need(page["notes"], "Incompatible Cortex answer.")
            notes += page["notes"]
            rest = page["rest"]
        status, more = backups.result() if backups else ({}, [])
    known, cursor = listed["records"], listed.get("next_cursor") if cfg.get("shared") else None
    while cursor:
        (page,), _ = read_steps(cfg, [{"op": "list", "limit": PAGE, "cursor": cursor}])
        known, cursor = known + page["records"], page["next_cursor"]
    sources = {r["record_id"]: r for r in known}
    me = parse(Path(paths(cfg)[0]).read_bytes())["principal"] if cfg.get("shared") else None
    out = []
    for row in notes:
        # One longer than a whole page comes cut: it is asked for whole.
        if row.get("cut"):
            row = records(cfg, [row["record_id"]])[0][0]
        entry = note(row, ("record_id", "recorded_at", "observed_at", "text"))
        known = sources.get(row["record_id"])
        if known:
            entry.update(source_ref=told_by(me, known), version=known["version"])
        out.append(entry)
    out = {"records": out, "other_projects": first["other_projects"]}
    if "also" in args:
        out["also"] = gathered(found)
    return dict(out, capacity=status.get("backup")), list(dict.fromkeys([*warnings, *more]))


def history(cfg, args):
    """The versions of one note, oldest first. Only a Cortex that keeps them can give them."""
    ident, none = args["record_id"], "This memory does not offer the history of a note."
    gone = {"versions": [], "truncated": False, "state": "withdrawn"}
    need(cfg["kind"] != "dome", none)
    if cfg.get("read"):
        (step,), warnings = read_steps(cfg, [{"op": "history", "record_id": ident}])
        if step["status"] == "not_found":
            fail("NOT_FOUND", cfg=cfg)
        if step["status"] == "withdrawn":
            return gone, warnings
        versions = [(v["state"], v) for v in step["versions"]]
        truncated = False
    else:
        # The built-in engine has no server.
        need(cfg["mcp"] or (Path(cfg["repo"]) / "src/mcp.ts").is_file(), none)
        with server(cfg) as s:
            need(any(t["name"] == "cortex_history" for t in s.tools()), none)
            try:
                data, warnings = asked(s, cfg, "history", {"record_id": ident})
            except Refused:
                # The server has no history of a withdrawn note: the note itself tells them apart.
                row, warnings = asked(s, cfg, "get", {"record_id": ident})
                if row.get("withdrawn_at") is None:
                    raise
                return gone, warnings
        versions = [
            ("current" if v["validity"] == "vigente" else "replaced", v) for v in data["versions"]
        ]
        truncated = data["truncated"]
    keys = ("record_id", "text", "observed_at", "recorded_at", "replaced_at")
    rows = [dict({k: v.get(k) for k in keys}, state=state) for state, v in versions]
    return {"versions": rows, "truncated": truncated}, warnings


def said(stderr):
    """The error, its detail and the warnings that a Cortex command wrote."""
    warnings = []
    error, detail = "UNAVAILABLE", None
    for raw in stderr.splitlines():
        try:
            msg = parse(raw)
        except (ValueError, Stop):
            continue
        if isinstance(msg, dict) and "error" in msg:
            error, detail = msg["error"], msg.get("detail")
        if isinstance(msg, dict) and "warning" in msg:
            warnings.append(safe_code(msg["warning"]))
    return error, detail, warnings


def restore(cfg, bundle, watermark):
    """Build a new base from an export. The ledger beside it must reach the mark given."""
    proc = subprocess.run(
        [*node(), str(Path(cfg["repo"]) / "src/cli.ts"), "restore", *paths(cfg)],
        input=bundle,
        capture_output=True,
        env={**environment(cfg), "CORTEX_WITHDRAWAL_WATERMARK": watermark},
        cwd=cfg["repo"],
        timeout=60,
    )
    if proc.returncode:
        try:
            fail(*said(proc.stderr)[:2], cfg)
        except Stop as e:
            raise Stop(f"Cortex refused the copy. Your files were left as they were. {e}") from None


def server(cfg):
    """The memory's own MCP server, with every tool it offers in this edition."""
    if cfg["kind"] == "dome":
        need(cfg["command"], "This dome is a folder, without a server of its own.")
        return dome.Server(cfg).session
    src = Path(cfg["repo"]) / "src"
    need((src / "mcp.ts").is_file(), "The built-in engine has no MCP server. Run ./savia setup.")
    cmd = [*node(), str(src / "mcp.ts"), *paths(cfg)]
    return mcp.Session(cmd, src.parent, environment(cfg))


def asked(session, cfg, tool, arguments):
    """One tool of the MCP server: its data and the codes of what it warns of."""
    ok, value = session.call("cortex_" + tool, arguments)
    if not ok:
        fail(*reported(value), cfg)
    warned = value.get("warnings", [])
    need(
        value.get("status") == "ok" and type(value.get("data")) is dict and type(warned) is list,
        f"Incompatible Cortex answer to cortex_{tool}.",
    )
    codes = [safe_code(w.get("code") if isinstance(w, dict) else w) for w in warned]
    return value["data"], codes


def through_mcp(cfg, op, args):
    with server(cfg) as s:
        warnings = {}

        def one(tool, arguments):
            data, codes = asked(s, cfg, tool, arguments)
            warnings.update(dict.fromkeys(codes))
            return data

        def whole(arguments):
            row = one("get", arguments)
            return {k: v for k, v in row.items() if v is not None or k not in ("kind", "project")}

        if op == "get":
            out = [whole(a) for a in args]
        elif op == "recall":
            limit = args["limit"]
            found = [one(q[0], {"query": q[1], "limit": limit})["hits"] for q in args["queries"]]
            ids = dict.fromkeys(h["record_id"] for hits in found for h in hits)
            out = {"records": [whole({"record_id": i}) for i in ids]}
        else:
            out = one(op, args)
        return out, list(warnings)


def by_parts(cfg, idents):
    """`records` of any number of notes: each may take up to 64 KB of one answer."""
    rows, warnings = [], []
    for i in range(0, len(idents), PART):
        found, w = records(cfg, idents[i : i + PART])
        rows += found
        warnings += [x for x in w if x not in warnings]
    return rows, warnings


def records(cfg, idents):
    """Several records in one start, in the order asked."""
    rows, w = invoke(cfg, "get", [{"record_id": i} for i in idents])
    need(len(rows) == len(idents), "The memory returned another number of records.")
    for ident, row in zip(idents, rows):
        need(
            row["record_id"] == ident and type(row["version"]) is int,
            "The memory returned another reference.",
        )
        if row["withdrawn_at"] is not None:
            row["text"] = None
    return rows, w


def recall(cfg, queries, limit):
    """What the searches find, and what the memory warns of."""
    asked_ = {"queries": [list(q) for q in queries], "limit": limit}
    found, warnings = invoke(cfg, "recall", asked_)
    return {**found, "warnings": warnings}


def status(cfg):
    out = {
        "destination": cfg["kind"],
        "space": space(cfg)[:12],
        "mode": "read_only" if cfg["read_only"] else "manage",
    }
    if is_new(cfg):
        return dict(out, state="new", next="./savia memory init")
    if cfg["kind"] != "dome":
        db = Path(paths(cfg)[1])
        out["write_access_expected"] = (
            not cfg["read_only"]
            and os.access(db, os.W_OK)
            and os.access(db.parent, os.W_OK | os.X_OK)
        )
    data, w = invoke(cfg, "status", {})
    return dict(out, state="available", capacity=data["backup"], warnings=w)


def init(cfg):
    if is_new(cfg):
        node()
        d = Path(cfg["dir"])
        save(d / "scope.json", OWN)
        invoke(cfg, "init", {})
    if cfg["local"] and not (Path(cfg["dir"]) / ".created").exists():
        save(Path(cfg["dir"]) / ".created", {"created": utc()})
    return status(cfg)


def prepare(name=None):
    if name is None and brains.table()["default"] is None and brains.current() == "main":
        found = where()
        need(
            not found or not found["exists"],
            "No memory chosen yet, and there is a default one. Choose with ./savia setup.",
        )
    with lock():
        return init(configuration(name))
