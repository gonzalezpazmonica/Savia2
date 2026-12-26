"""Ficheros privados, validación de entradas y errores públicos de Savia2."""

import fcntl
import hashlib
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def home_path():
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    fallback = root / "savia2" / sha(os.fsencode(ROOT))[:16]
    return Path(os.environ.get("SAVIA2_HOME") or fallback).expanduser().resolve()


class Stop(Exception):
    """Denegación o dependencia ausente. El detalle nunca contiene la entrada."""


def need(condition, why):
    if not condition:
        raise Stop(why)


def name(value):
    need(
        type(value) is str and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}[a-z0-9]|[a-z0-9]", value),
        "Identificador inválido. Usa minúsculas, cifras y guiones.",
    )
    return value


def line(s, limit=500):
    need(
        isinstance(s, str)
        and 0 < len(s.strip()) <= limit
        and all(c.isprintable() or c in "\t\n\r" for c in s),
        "Texto vacío, demasiado largo o con controles.",
    )
    return s.strip()


def unique(items):
    d = dict(items)
    need(len(d) == len(items), "JSON con claves duplicadas.")
    return d


def invalid(n):
    raise Stop("Número JSON no finito.")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def stdin(max_bytes=65536):
    need(not sys.stdin.isatty(), "Se requiere entrada por tubería o redirección.")
    b = sys.stdin.buffer.read(max_bytes + 1)
    need(0 < len(b) <= max_bytes, "Entrada vacía o demasiado larga.")
    return b


def encode(data):
    return (
        json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def home():
    d = home_path()
    need(
        not d.is_relative_to(ROOT) and not ROOT.is_relative_to(d),
        "El estado debe estar fuera del proyecto en una carpeta dedicada.",
    )
    if d.exists():
        st = d.stat()
        need(
            d.is_dir() and st.st_uid == os.getuid() and st.st_mode & 0o077 == 0,
            "Usa un directorio personal dedicado con permisos 700 en SAVIA2_HOME.",
        )
    return d


def private(path):
    d = home()
    need(
        path == d or (path.is_relative_to(d) and path.resolve() == path),
        "Ruta privada inesperada o enlace simbólico.",
    )
    return path


def read(path, default=None):
    private(path)
    return parse(path.read_bytes()) if path.exists() else default


def save(path, data):
    write_bytes(path, encode(data))


def write_bytes(path, payload):
    private(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        dirfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dirfd)
        finally:
            os.close(dirfd)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextmanager
def lock():
    d = home()
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    with private(d / ".lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def artifact(path):
    p = Path(path).expanduser()
    need(
        not p.is_symlink() and p.is_file() and p.stat().st_size <= 32_000_000,
        "Entrega no disponible, enlazada o mayor de 32 MB.",
    )
    return sha(p.read_bytes())
