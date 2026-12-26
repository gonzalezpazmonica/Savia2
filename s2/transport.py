"""Cortex local. La CLI materializa las escrituras. MCP o Store ofrecen las lecturas."""

import os
import re
import select
import shutil
import subprocess
import time
from pathlib import Path

from .base import (
    ROOT,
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
    need(exe, "Falta Node.js 22.16+ con SQLite FTS5. Savia2 puede trabajar sin memoria.")
    return [str(Path(exe).resolve()), *NODE_OPTS]


def signature(repo):
    """Fijar las fuentes seleccionadas, no la base mutable."""
    src = repo / "src"
    for p in (src / "store.ts", src / "cli.ts", src / "identity.ts", repo / "package.json"):
        need(p.is_file(), "No se reconoce una distribución de Savia Cortex.")
    if repo == ENGINE:
        for record in (repo / "SHA256SUMS").read_text().splitlines():
            pin, path = record.split("  ", 1)
            need(
                sha((repo / path).read_bytes()) == pin,
                "Cortex integrado modificado. Comprueba su procedencia.",
            )
    files = sorted(
        list(src.glob("*.ts"))
        + list((src / "stopwords").glob("*.txt"))
        + [repo / "package.json"]
        + [p for p in [repo / "package-lock.json"] if p.is_file()]
    )
    need(all(p.resolve().is_relative_to(repo) for p in files), "Origen de Cortex inesperado.")
    return sha(encode([(p.name, sha(p.read_bytes())) for p in files]))


def settings():
    path = home() / "cortex.json"
    cfg = read(path, {"local": True})
    need(
        type(cfg) is dict and type(cfg.get("local")) is bool,
        "Perfil de Cortex incompleto. Vuelve a seleccionar el destino.",
    )
    return cfg


def switch(
    repo=None, directory=None, readonly=False, mcp=False, keys=None, scope_file=None, database=None
):
    """Conexión explícita a un almacén existente o al espacio local propio."""
    with lock():
        p = home() / "cortex.json"
        if database or scope_file:
            need(
                database and scope_file and not directory,
                "Proporciona ámbito y base juntos, sin --home.",
            )
            directory = Path(database).expanduser().resolve().parent
        if directory is None:
            cfg = configuration(local=True)
            out = status(cfg)
        else:
            d = Path(directory).expanduser().resolve()
            project = Path(repo).expanduser().resolve() if repo else ENGINE
            need(not d.is_relative_to(ROOT), "El almacén debe estar fuera de Git.")
            need(
                not mcp or (project / "src/mcp.ts").is_file(),
                "MCP exige el repositorio completo de Cortex.",
            )
            scope = Path(scope_file).expanduser().resolve() if scope_file else d / "scope.json"
            db = Path(database).expanduser().resolve() if database else d / "cortex.sqlite"
            need(
                scope.is_file() and db.is_file() and not scope.is_relative_to(ROOT),
                "Se requiere un ámbito externo y una base existente.",
            )
            xdg = Path(os.environ.get("XDG_STATE_HOME", ""))
            root = xdg if xdg.is_absolute() else Path.home() / ".local/state"
            default = d / "estado" if (d / ".created").is_file() else root / "savia-cortex"
            keys = keys or os.environ.get("CORTEX_STATE_DIR") or default
            cfg = {
                "local": False,
                "repo": str(project),
                "dir": str(d),
                "lectura": readonly,
                "mcp": mcp,
                "scope_file": str(scope),
                "database": str(db),
                "scope": sha(scope.read_bytes()),
                "motor": signature(project),
                "keys": str(Path(keys).expanduser().resolve()),
            }
            if cfg["keys"]:
                need(
                    not Path(cfg["keys"]).is_relative_to(ROOT),
                    "El llavero debe estar fuera del proyecto.",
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
            "lectura": False,
            "mcp": False,
            "keys": str(d / "estado"),
            "motor": signature(ENGINE),
        }
    d = Path(cfg["dir"])
    s, db = map(Path, paths(cfg))
    profile = d / ".created"
    if own:
        expected = {"principal": "savia2-local", "namespace": "personal"}
        need(
            not d.is_symlink() and (not d.exists() or d.stat().st_mode & 0o077 == 0),
            "Comprueba los permisos del espacio local.",
        )
        if not s.exists():
            need(
                not db.exists() and not profile.exists(),
                "Falta el ámbito original. Recupera el estado.",
            )
        else:
            need(not s.is_symlink() and read(s) == expected, "Ámbito local cambiado.")
        cfg["scope"] = sha(encode(expected))
        need(
            db.exists() or not profile.exists(),
            "Falta la base local. Recupera la última copia y sus retiradas.",
        )
    else:
        need(
            d.resolve() == d
            and db.resolve() == db
            and s.resolve() == s
            and db.is_file()
            and s.is_file()
            and sha(s.read_bytes()) == cfg["scope"],
            "Base o identidad de Cortex ausente o cambiada. Vuelve a vincularla.",
        )
        need(
            signature(Path(cfg["repo"])) == cfg["motor"],
            "Ha cambiado Cortex. Revisa la versión y vuelve a conectar.",
        )
    need(
        not db.is_symlink() and not s.is_symlink() and not db.resolve().is_relative_to(ROOT),
        "Ubicación de memoria no admitida.",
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
        "Operación no habilitada.",
    )
    if op in ("batch", "init", "export"):
        need(not cfg["lectura"], "Perfil de solo lectura.")
    if op == "init":
        need(cfg["local"], "Solo se inicializa el espacio propio.")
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
    need(len(proc.stdout) < 12 * 1024 * 1024, "Salida de Cortex inesperada.")
    return parse(proc.stdout), warnings


def status(cfg):
    out = {
        "destino": "propio" if cfg["local"] else "vinculado",
        "espacio": sha(encode([paths(cfg)[1], cfg["scope"]]))[:12],
        "modo": "lectura" if cfg["lectura"] else "gestion",
        "consulta": "mcp" if cfg["mcp"] else "local",
    }
    if cfg["local"] and not Path(paths(cfg)[1]).exists():
        return dict(out, estado="nuevo", instruccion="./savia cortex iniciar")
    db = Path(paths(cfg)[1])
    out["acceso_escritura_preliminar"] = (
        not cfg["lectura"] and os.access(db, os.W_OK) and os.access(db.parent, os.W_OK | os.X_OK)
    )
    data, w = invoke(cfg, "status", {})
    return dict(out, estado="disponible", capacidad=data["backup"], avisos=w)


def init(cfg):
    if cfg["local"] and not Path(paths(cfg)[1]).exists():
        node()
        d = Path(cfg["dir"])
        save(d / "scope.json", {"principal": "savia2-local", "namespace": "personal"})
        invoke(cfg, "init", {})
    if cfg["local"] and not (Path(cfg["dir"]) / ".created").exists():
        save(Path(cfg["dir"]) / ".created", {"creado": utc()})
    return status(cfg)


def mcp_call(cfg, op, args):
    """Cliente JSON-RPC breve. Solo cuatro métodos, sin registro en Claude ni npm local."""
    need(op in ("status", "search", "find", "get"), "Método MCP fuera de alcance.")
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
                    "Tiempo MCP agotado.",
                )
                part = os.read(proc.stdout.fileno(), 65536)
                need(part, "Cortex MCP no disponible. Revisa su instalación y el ámbito.")
                buf.extend(part)
                need(len(buf) < 1024 * 1024, "Resultado MCP excesivo.")
            row, _, rest = buf.partition(b"\n")
            buf[:] = rest
            answer = parse(row)
            need(time.monotonic() < end and answer.get("jsonrpc") == "2.0", "Trama MCP inválida.")
            if "id" not in answer:
                continue
            need(answer["id"] == n and "result" in answer, "Solicitud MCP rechazada.")
            return answer["result"]

    try:
        initial = send(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "savia2", "version": "0.1.0"},
            },
            1,
        )
        need(
            initial.get("protocolVersion") == "2025-11-25"
            and initial.get("serverInfo", {}).get("name") == "savia-cortex",
            "Servidor o protocolo MCP incompatible.",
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
            "Respuesta de Cortex incompatible.",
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
