"""Local Cortex. Its CLI performs writes. MCP or Store serve reads."""

import os
import re
import select
import shutil
import subprocess
import time
from pathlib import Path

from .base import (
    ROOT,
    VERSION,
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

ENGINE = ROOT / "vendor" / "cortex"
LOCAL = ROOT / "tools" / "local-read.mjs"
NODE_OPTS = ["--experimental-strip-types", "--disable-warning=ExperimentalWarning"]


def node():
    exe = shutil.which("node")
    need(exe, "Node.js 22.16+ with SQLite FTS5 is missing. Savia2 can work without memory.")
    return [str(Path(exe).resolve()), *NODE_OPTS]


def signature(repo):
    """Pin the selected sources, not the changing database."""
    src = repo / "src"
    for p in (src / "store.ts", src / "cli.ts", src / "identity.ts", repo / "package.json"):
        need(p.is_file(), "This is not a recognisable Savia Cortex distribution.")
    if repo == ENGINE:
        for record in (repo / "SHA256SUMS").read_text().splitlines():
            pin, path = record.split("  ", 1)
            need(
                sha((repo / path).read_bytes()) == pin,
                "Built-in Cortex modified. Check where it comes from.",
            )
    files = sorted(
        list(src.glob("*.ts"))
        + list((src / "stopwords").glob("*.txt"))
        + [repo / "package.json"]
        + [p for p in [repo / "package-lock.json"] if p.is_file()]
    )
    need(all(p.resolve().is_relative_to(repo) for p in files), "Unexpected Cortex origin.")
    return sha(encode([(p.name, sha(p.read_bytes())) for p in files]))


def settings():
    path = home() / "cortex.json"
    cfg = read(path, {"local": True})
    need(
        type(cfg) is dict
        and type(cfg.get("local")) is bool
        and (cfg["local"] or {"read_only", "engine", "mcp"} <= set(cfg)),
        "Incomplete Cortex profile. Choose the destination again.",
    )
    return cfg


def switch(
    repo=None, directory=None, readonly=False, mcp=False, keys=None, scope_file=None, database=None
):
    """Explicit connection to an existing store or to the own local space."""
    with lock():
        p = home() / "cortex.json"
        if database or scope_file:
            need(
                database and scope_file and not directory,
                "Give scope and database together, without --home.",
            )
            directory = Path(database).expanduser().resolve().parent
        if directory is None:
            cfg = configuration(local=True)
            out = status(cfg)
        else:
            d = Path(directory).expanduser().resolve()
            project = Path(repo).expanduser().resolve() if repo else ENGINE
            need(not d.is_relative_to(ROOT), "The store must be outside Git.")
            need(
                not mcp or (project / "src/mcp.ts").is_file(),
                "MCP needs the complete Cortex repository.",
            )
            scope = Path(scope_file).expanduser().resolve() if scope_file else d / "scope.json"
            db = Path(database).expanduser().resolve() if database else d / "cortex.sqlite"
            need(
                scope.is_file() and db.is_file() and not scope.is_relative_to(ROOT),
                "An external scope and an existing database are required.",
            )
            xdg = Path(os.environ.get("XDG_STATE_HOME", ""))
            root = xdg if xdg.is_absolute() else Path.home() / ".local/state"
            default = root / "savia-cortex"
            if (d / ".created").is_file():
                # A space created by Savia2. Version 0.1 called this folder "estado".
                default = d / "estado" if (d / "estado").is_dir() else d / "state"
            keys = keys or os.environ.get("CORTEX_STATE_DIR") or default
            cfg = {
                "local": False,
                "repo": str(project),
                "dir": str(d),
                "read_only": readonly,
                "mcp": mcp,
                "scope_file": str(scope),
                "database": str(db),
                "scope": sha(scope.read_bytes()),
                "engine": signature(project),
                "keys": str(Path(keys).expanduser().resolve()),
            }
            if cfg["keys"]:
                need(
                    not Path(cfg["keys"]).is_relative_to(ROOT),
                    "The key folder must be outside the project.",
                )
            profile = configuration(explicit=cfg)
            out = status(profile)
            if mcp:
                mcp_call(profile, "status", {})
        save(p, cfg if directory is not None else {"local": True})
        return out


def configuration(local=False, explicit=None):
    cfg = explicit if explicit is not None else ({"local": True} if local else settings())
    own = cfg.get("local", True)
    if own:
        d = private(home() / "cortex")
        cfg = {
            "repo": str(ENGINE),
            "dir": str(d),
            "local": True,
            "read_only": False,
            "mcp": False,
            "keys": str(d / "state"),
            "engine": signature(ENGINE),
        }
    d = Path(cfg["dir"])
    s, db = map(Path, paths(cfg))
    profile = d / ".created"
    if own:
        expected = {"principal": "savia2-local", "namespace": "personal"}
        need(
            not d.is_symlink() and (not d.exists() or d.stat().st_mode & 0o077 == 0),
            "Check the permissions of the local space.",
        )
        if not s.exists():
            need(
                not db.exists() and not profile.exists(),
                "The original scope is missing. Recover the state.",
            )
        else:
            need(not s.is_symlink() and read(s) == expected, "The local scope has changed.")
        cfg["scope"] = sha(encode(expected))
        need(
            db.exists() or not profile.exists(),
            "The local database is missing. Recover the latest backup and its withdrawals.",
        )
    else:
        need(
            d.resolve() == d
            and db.resolve() == db
            and s.resolve() == s
            and db.is_file()
            and s.is_file()
            and sha(s.read_bytes()) == cfg["scope"],
            "The Cortex database or identity is missing or has changed. Connect it again.",
        )
        need(
            signature(Path(cfg["repo"])) == cfg["engine"],
            "Cortex has changed. Review the version and connect again.",
        )
    need(
        not db.is_symlink() and not s.is_symlink() and not db.resolve().is_relative_to(ROOT),
        "Memory location not allowed.",
    )
    return cfg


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
    d = Path(cfg["dir"])
    return [
        cfg.get("scope_file", str(d / "scope.json")),
        cfg.get("database", str(d / "cortex.sqlite")),
    ]


def safe_code(raw):
    return (
        raw
        if isinstance(raw, str) and re.fullmatch(r"[A-Z][A-Z_0-9]{1,63}", raw)
        else "UNAVAILABLE"
    )


def invoke(cfg, op, args):
    src = Path(cfg["repo"]) / "src"
    need(
        op in ("init", "status", "get", "search", "find", "batch", "export"),
        "Operation not enabled.",
    )
    if op in ("batch", "init", "export"):
        need(not cfg["read_only"], "Read-only profile.")
    if op == "init":
        need(cfg["local"], "Only the own space can be initialised.")
    if op in ("get", "search", "find") and cfg["mcp"]:
        return mcp_call(cfg, op, args), []
    cmd = node()
    if op in ("batch", "export"):
        cmd += [str(src / "cli.ts"), op, *paths(cfg)]
    else:
        cmd += [str(LOCAL), str(src), *paths(cfg), op]
    proc = subprocess.run(
        cmd,
        input=encode(args),
        capture_output=True,
        env=environment(cfg),
        cwd=src.parent,
        timeout=18,
    )
    warnings = []
    error = "UNAVAILABLE"
    for raw in proc.stderr.splitlines():
        try:
            msg = parse(raw)
        except (ValueError, Stop):
            continue
        if isinstance(msg, dict) and "error" in msg:
            error = safe_code(msg["error"])
        if isinstance(msg, dict) and "warning" in msg:
            warnings.append(safe_code(msg["warning"]))
    if proc.returncode:
        raise Stop("Cortex · " + error)
    need(len(proc.stdout) < 12 * 1024 * 1024, "Unexpected Cortex output.")
    return parse(proc.stdout), warnings


def status(cfg):
    out = {
        "destination": "own" if cfg["local"] else "connected",
        "space": sha(encode([paths(cfg)[1], cfg["scope"]]))[:12],
        "mode": "read_only" if cfg["read_only"] else "manage",
        "reads": "mcp" if cfg["mcp"] else "local",
    }
    if cfg["local"] and not Path(paths(cfg)[1]).exists():
        return dict(out, state="new", next="./savia cortex init")
    db = Path(paths(cfg)[1])
    out["write_access_expected"] = (
        not cfg["read_only"] and os.access(db, os.W_OK) and os.access(db.parent, os.W_OK | os.X_OK)
    )
    data, w = invoke(cfg, "status", {})
    return dict(out, state="available", capacity=data["backup"], warnings=w)


def init(cfg):
    if cfg["local"] and not Path(paths(cfg)[1]).exists():
        node()
        d = Path(cfg["dir"])
        save(d / "scope.json", {"principal": "savia2-local", "namespace": "personal"})
        invoke(cfg, "init", {})
    if cfg["local"] and not (Path(cfg["dir"]) / ".created").exists():
        save(Path(cfg["dir"]) / ".created", {"created": utc()})
    return status(cfg)


def mcp_call(cfg, op, args):
    """Short JSON-RPC client. Four methods only, with no registration in Claude and no local npm."""
    need(op in ("status", "search", "find", "get"), "MCP method out of scope.")
    src = Path(cfg["repo"]) / "src"
    cmd = node() + [str(src / "mcp.ts"), *paths(cfg)]
    proc = subprocess.Popen(
        cmd,
        cwd=src.parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=environment(cfg),
        bufsize=0,
    )
    end = time.monotonic() + 14
    buf = bytearray()

    def send(method, params, n=None):
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if n is not None:
            msg["id"] = n
        proc.stdin.write(encode(msg))
        if n is None:
            return
        while True:
            while b"\n" not in buf:
                need(
                    select.select([proc.stdout], [], [], max(0, end - time.monotonic()))[0],
                    "MCP timed out.",
                )
                part = os.read(proc.stdout.fileno(), 65536)
                need(part, "Cortex MCP unavailable. Check its installation and the scope.")
                buf.extend(part)
                need(len(buf) < 1024 * 1024, "MCP result too large.")
            row, _, rest = buf.partition(b"\n")
            buf[:] = rest
            answer = parse(row)
            need(time.monotonic() < end and answer.get("jsonrpc") == "2.0", "Invalid MCP frame.")
            if "id" not in answer:
                continue
            need(answer["id"] == n and "result" in answer, "MCP request refused.")
            return answer["result"]

    try:
        initial = send(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "savia2", "version": VERSION},
            },
            1,
        )
        need(
            initial.get("protocolVersion") == "2025-11-25"
            and initial.get("serverInfo", {}).get("name") == "savia-cortex",
            "Incompatible MCP server or protocol.",
        )
        send("notifications/initialized", {})
        result = send("tools/call", {"name": "cortex_" + op, "arguments": args}, 2)
        if result.get("isError"):
            raise Stop("Cortex · " + safe_code(result["content"][0]["text"]))
        obj = result.get("structuredContent", {})
        need(
            set(obj) == {"schema_version", "status", "warnings", "data"}
            and obj["schema_version"] == "1"
            and obj["status"] == "ok"
            and obj["warnings"] == []
            and type(obj["data"]) is dict,
            "Incompatible Cortex answer.",
        )
        return obj["data"]
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()
