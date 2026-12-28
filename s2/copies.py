"""Copies of the Cortex that Savia2 keeps: making them and recovering from one."""

import json
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import brains
from . import transport as ct
from .base import Stop, home, lock, need, parse, private, sha, utc, write_bytes

space = ct.space


def safety_copies(repo):
    """Before another engine opens the databases, export each one with the engine that wrote it."""
    for name in brains.table()["brains"]:
        if brains.entry(name)["kind"] == "dome":
            continue
        cfg = ct.configuration(name, using={"repo": str(repo), "mcp": False})
        if not (ct.is_new(cfg) or cfg["read_only"]):
            bundle(cfg, "engine")


KEEP = {"daily": 7, "engine": 3}


def daily_copies():
    """One copy a day of each Cortex that Savia2 keeps, if it has changed. Returns the failures."""
    failed = {}
    for name in brains.table()["brains"]:
        if brains.entry(name)["kind"] != "own":
            continue
        try:
            with lock():
                cfg = ct.configuration(name)
                if ct.is_new(cfg):
                    continue
                folder, db = home() / "backups" / space(cfg), Path(ct.paths(cfg)[1])
                done = sorted(folder.glob("daily-*"))
                fresh = done and done[-1].name.startswith("daily-" + utc()[:10])
                changed = max(p.stat().st_mtime for p in db.parent.glob(db.name + "*"))
                idle = done and done[-1].stat().st_mtime > changed
                if not (fresh or idle):
                    bundle(cfg, "daily")
        except (Stop, OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as e:
            failed[name] = str(e) if isinstance(e, Stop) else "The copy could not be made."
    return failed


def backup():
    with lock():
        cfg = ct.configuration()
        need(cfg["kind"] != "dome", "A dome is backed up with its own tools.")
        return bundle(cfg)


def bundle(cfg, reason="manual"):
    """A native Cortex bundle, checked. Over its limit, a copy of the database file."""
    folder = home() / "backups" / space(cfg)
    stem = f"{reason}-{utc()[:19].replace(':', '')}-{uuid4().hex[:6]}"
    try:
        data, w = ct.invoke(cfg, "export", {})
    except Stop as e:
        if "LIMIT_EXCEEDED" not in str(e):
            raise
        path = private(folder / (stem + ".sqlite"))
        out = raw_copy(cfg, path)
    else:
        need(
            data.get("schema_version") == 2 and data.get("watermark"),
            "Export without a withdrawal mark.",
        )

        # Cortex uses the order of attributes for the seal of the bundle.
        def dump(x):
            return json.dumps(
                x, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode()

        need(
            sha(dump({k: v for k, v in data.items() if k != "sha256"})) == data["sha256"],
            "The seal of the Cortex bundle does not match.",
        )
        path = folder / (stem + ".json")
        write_bytes(path, dump(data) + b"\n")
        out = {"records": len(data["records"]), "watermark": data["watermark"], "warnings": w}
        out["seal"] = data["sha256"]
    # Only after a good copy, and only those of the same reason.
    for old in sorted(folder.glob(reason + "-*"))[: -KEEP.get(reason, 10**6)]:
        old.unlink()
    return {"file": str(path), **out, "encrypted": False}


def raw_copy(cfg, path):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = sqlite3.connect(Path(ct.paths(cfg)[1]).as_uri() + "?mode=ro", uri=True)
    target = sqlite3.connect(path)
    try:
        source.backup(target)
        need(
            target.execute("PRAGMA quick_check").fetchone()[0] == "ok",
            "The database is damaged. It was not copied.",
        )
        rows = target.execute("SELECT count(*) FROM records").fetchone()[0]
    except (Stop, sqlite3.Error):
        path.unlink(missing_ok=True)
        raise
    finally:
        source.close()
        target.close()
    return {"records": rows, "warnings": ["OVER_BACKUP_LIMIT"]}


def restore(file=None):
    """Recover the Cortex that Savia2 keeps. The current files are set aside, never deleted.

    The withdrawal journal stays in place, so what was withdrawn after the copy does not return.
    """
    with lock():
        entry = brains.entry(brains.current())
        need(entry["kind"] == "own", "Only for the Cortex kept by Savia2. Use its own procedure.")
        cfg = ct.own(brains.current(), check=False)
        folder, db = home() / "backups" / space(cfg), Path(ct.paths(cfg)[1])
        copies = sorted(folder.glob("*-*"), key=lambda p: p.stat().st_mtime_ns)
        source = private(folder / Path(file).name) if file else copies[-1] if copies else None
        need(source and source.is_file(), "There is no copy to recover.")
        aside = db.parent / ("damaged-" + uuid4().hex[:8])
        aside.mkdir(mode=0o700)
        moved = [p for p in db.parent.glob(db.name + "*") if not p.name.endswith(".withdrawn")]
        for p in moved:
            p.rename(aside / p.name)
        try:
            if source.suffix == ".sqlite":
                write_bytes(db, source.read_bytes())
            else:
                ct.restore(cfg, source.read_bytes(), parse(source.read_bytes())["watermark"])
            state = ct.status(ct.configuration())
        except BaseException:
            for p in db.parent.glob(db.name + "*"):
                if not p.name.endswith(".withdrawn"):
                    p.unlink()
            for p in moved:
                (aside / p.name).rename(p)
            aside.rmdir()
            raise
        # Notes saved after the copy are gone. Forget their receipts, so they can be saved again.
        limit = datetime.fromtimestamp(source.stat().st_mtime, timezone.utc)
        lost = 0
        for p in (home() / "receipts" / space(cfg)).glob("op-*.json"):
            if datetime.fromtimestamp(p.stat().st_mtime, timezone.utc) > limit:
                p.rename(p.with_suffix(".lost"))
                lost += 1
        return {
            "restored_from": source.name,
            "copy_made": limit.isoformat(timespec="minutes"),
            "operations_after_the_copy": lost,
            "set_aside": str(aside),
            **state,
        }
