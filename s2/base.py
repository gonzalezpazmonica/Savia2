"""Private files, input validation and public errors for Savia2."""

import fcntl
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.5.0"


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def home_path():
    """One profile per person. A copy of Savia2 in another folder finds the same memory."""
    chosen = os.environ.get("SAVIA2_HOME")
    if chosen:
        return Path(chosen).expanduser().resolve()
    root = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "savia2"
    old = root / sha(os.fsencode(ROOT))[:16]
    # Until 0.2 the profile depended on the folder of the project. Keep using it if it exists.
    here = old if old.is_dir() and not (root / "main").exists() else root / "main"
    return here.expanduser().resolve()


class Stop(Exception):
    """A refusal or a missing dependency. The detail never contains the input."""


class Refused(Stop):
    """The destination answered and said no. Trying again later would not help."""


class Damaged(Stop):
    """A private file that cannot be used. The setup sets it aside."""


def need(condition, why):
    if not condition:
        raise Stop(why)


def name(value):
    need(
        type(value) is str and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,98}[a-z0-9]|[a-z0-9]", value),
        "Invalid identifier. Use lowercase letters, digits and hyphens.",
    )
    return value


# Marks that change the order of what is seen, so that a text reads as something else.
REORDER = set("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


# Invisible letters can hide an instruction. Their only honest use is inside some flags.
FLAG = re.compile("\U0001f3f4[\U000e0020-\U000e007e]{1,8}\U000e007f")


def visible(s):
    return not any(
        (c not in "\t\n\r" and unicodedata.category(c) in ("Cc", "Cs"))
        or c in REORDER
        or "\U000e0000" <= c <= "\U000e007f"
        for c in FLAG.sub("", s)
    )


def line(s, limit=500):
    """Any language, emoji and typographic space. No control characters or hidden text."""
    need(
        isinstance(s, str) and 0 < len(s.strip()) <= limit and visible(s),
        "Text is empty, too long or has control characters.",
    )
    return s.strip()


def unique(items):
    d = dict(items)
    need(len(d) == len(items), "JSON has duplicate keys.")
    return d


def invalid(n):
    raise Stop("JSON number is not finite.")


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def stdin(max_bytes=65536):
    need(not sys.stdin.isatty(), "Input must come from a pipe or a redirection.")
    b = sys.stdin.buffer.read(max_bytes + 1)
    need(0 < len(b) <= max_bytes, "Input is empty or too long.")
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
        "State must live outside the project, in a dedicated folder.",
    )
    if d.exists():
        st = d.stat()
        need(
            d.is_dir() and st.st_uid == os.getuid() and st.st_mode & 0o077 == 0,
            "Use a dedicated personal directory with 700 permissions for SAVIA2_HOME.",
        )
        # Savia2 0.1 kept the same files under Spanish names. Mixing both would lose deduplication keys.
        need(
            not any((d / old).exists() for old in ("tareas", "recibos")),
            "This state belongs to Savia2 0.1. Choose a new SAVIA2_HOME and see docs/MEMORY.md#coming-from-01.",
        )
    return d


def private(path):
    d = home()
    need(
        path == d or (path.is_relative_to(d) and path.resolve() == path),
        "Unexpected private path or symbolic link.",
    )
    return path


def read(path, default=None, keys=()):
    """A private JSON file. With `keys`, an object that has them, or it is damaged."""
    private(path)
    if not path.exists():
        return default
    try:
        data = parse(path.read_bytes())
        if keys or type(default) is dict:
            need(type(data) is dict and set(keys) <= set(data), "Unexpected content.")
        return data
    except (ValueError, OSError, RecursionError, Stop):
        why = f"The private file {path.name} is damaged. Run ./savia setup."
        raise Damaged(why) from None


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
        "File is missing, linked or larger than 32 MB.",
    )
    return sha(p.read_bytes())
