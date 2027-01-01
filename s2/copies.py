"""Copies of the Cortex that Savia2 keeps: making them and recovering from one.

A copy is a zip file with the export of Cortex (over its limit, the database), the withdrawal ledger
and `copy.json`, which holds the mark of that ledger. It is good only if the three match.
"""

import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import zipfile
import zlib
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

from . import brains
from . import transport as ct
from .base import Stop, home, lock, need, parse, private, read, save, sha, utc

space = ct.space

KEEP = {"daily": 7, "engine": 3}
ABOUT, EXPORT, DATABASE, LEDGER = "copy.json", "export.json", "cortex.sqlite", "withdrawn.jsonl"
NAME = re.compile(r"(daily|engine|manual)-.+\.(zip|json|sqlite)")
MARK = re.compile(r"(0|[1-9]\d{0,8}):[0-9a-f]{64}")
# Unfinished work. Whatever a cut leaves here is deleted later.
WORK = ".part-"
RETURNED = "returned.json"
# Beside the receipts, while a recovery has not ended.
RECOVERING = "recovering.json"
UNREADABLE = (
    OSError,
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    RuntimeError,
    EOFError,
    sqlite3.Error,
    zipfile.BadZipFile,
    zlib.error,
)


class Ledger:
    """A withdrawal ledger of Cortex: which notes were withdrawn, in order, and its marks."""

    def __init__(self, text, namespace):
        self.rows, self.broken = [], []
        for line in filter(None, text.split("\n")):
            try:
                row = parse(line)
                need(type(row["namespace"]) is str and type(row["id"]) is str, "")
                self.rows.append(row)
            except (Stop, ValueError, KeyError, TypeError, RecursionError):
                self.broken.append(line)
        mine = [row for row in self.rows if row["namespace"] == namespace]
        self.ids = list(dict.fromkeys(row["id"] for row in mine))
        # A note that a correction replaced left without being withdrawn: Cortex keeps its text.
        self.withdrawn = {row["id"] for row in mine if says(row) != REPLACED}
        self.marks = marks(self.ids)
        self.mark = self.marks[-1]


REPLACED, WITHDRAWN, MARKED = range(3)


def says(row):
    """How much a line of the ledger tells. In doubt it is a withdrawal, as in Cortex."""
    if "mark" in row:
        return MARKED
    return REPLACED if type(row.get("superseded_by")) is str else WITHDRAWN


@lru_cache(32)
def ledger_of(text, namespace):
    return Ledger(text, namespace)


def marks(ids):
    """The mark after each withdrawal, as Cortex computes it. The last one is the one in force."""
    seal = hashlib.sha256()
    out = [f"0:{seal.hexdigest()}"]
    for n, ident in enumerate(ids, 1):
        seal.update(f"{ident}\n".encode())
        out.append(f"{n}:{seal.hexdigest()}")
    return out


class Source(NamedTuple):
    """Something of the profile that remembers withdrawals: a receipt or a copy."""

    path: Path
    mark: str | None
    ids: list


class Content(NamedTuple):
    """What a good copy holds, once unpacked and checked."""

    kind: str
    file: Path
    notes: dict
    mark: str | None
    ledger: Ledger | None
    made: datetime


def safety_copies(repo):
    """Before another engine opens the databases, export each one with the engine that wrote it."""
    for name in brains.table()["brains"]:
        if brains.entry(name)["kind"] == "dome":
            continue
        cfg = ct.configuration(name, using={"repo": str(repo), "mcp": False})
        if not (ct.is_new(cfg) or cfg["read_only"]):
            bundle(cfg, "engine")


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
                folder, db = folder_of(cfg), Path(ct.paths(cfg)[1])
                put_back(cfg)
                sweep(db.parent)
                # First of all: a folder put back from another day has old dates and looks unchanged.
                forgotten = behind(cfg)
                need(
                    not forgotten,
                    f"The memory went back to an earlier day: it no longer knows {forgotten} "
                    "withdrawal(s) that its copies or receipts hold. No copy was made and none was "
                    "deleted. ./savia memory restore recovers the latest copy, or says which ones are missing.",
                )
                done = copies(folder, "daily")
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
        out = bundle(cfg)
        if not out["watermark"].startswith("0:"):
            out["key"] = key(cfg)
        return out


def key(cfg):
    file = Path(cfg["keys"]) / "withdrawal.key"
    return {
        "file": str(file),
        "found": file.is_file(),
        "why": "The copy does not hold this key. Keep it apart from the copies: Cortex needs it to "
        "recover one elsewhere and to recognise a withdrawn text.",
    }


def folder_of(cfg):
    return home() / "backups" / space(cfg)


def copies(folder, reason=""):
    return sorted(p for p in folder.glob(reason + "*") if NAME.fullmatch(p.name))


@contextmanager
def work(folder):
    """A private folder for unfinished files. Only whole ones leave it, in one step."""
    # Also for what SQLite, zipfile and Cortex create inside.
    mask = os.umask(0o077)
    try:
        with unfinished(folder) as here:
            yield here
    finally:
        os.umask(mask)


@contextmanager
def unfinished(folder):
    for d in reversed([folder, *folder.parents]):
        if d.is_relative_to(home()) and not d.exists():
            d.mkdir(mode=0o700)
    sweep(folder)
    here = Path(tempfile.mkdtemp(prefix=WORK, dir=folder))
    try:
        yield here
    finally:
        shutil.rmtree(here, ignore_errors=True)


def sweep(folder):
    """Delete what a cut left half done: it holds texts of notes."""
    for old in folder.glob(WORK + "*"):
        if time.time() - old.stat().st_mtime > 3600:
            shutil.rmtree(old, ignore_errors=True)


def install(new, path):
    """Put a finished file in its place, whole or not at all."""
    new.chmod(0o600)
    sync(new)
    os.replace(new, path)
    sync(path.parent)


def sync(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def bundle(cfg, reason="manual"):
    """The export of Cortex with its ledger, checked. Over its limit, the database file."""
    folder = folder_of(cfg)
    stem = f"{reason}-{utc()[:19].replace(':', '')}-{uuid4().hex[:6]}"
    made = datetime.now(timezone.utc).isoformat()
    db = ct.paths(cfg)[1]
    with work(folder) as here:
        try:
            # The texts that a correction replaced are history: an edition that keeps them gives them.
            data, w = ct.invoke(cfg, "export", {"history": True})
        except Stop as e:
            if "LIMIT_EXCEEDED" not in str(e):
                raise
            payload = here / DATABASE
            out = raw_copy(cfg, payload)
        else:
            need(genuine(data), "The seal of the Cortex bundle does not match.")
            payload = here / EXPORT
            payload.write_bytes(dump(data) + b"\n")
            out = {"records": len(data["records"]), "warnings": w, "seal": data["sha256"]}
        # After the notes: what is withdrawn meanwhile is then in the ledger, never the other way.
        text = ledger_text(Path(f"{db}.withdrawn"))
        namespace = parse(Path(ct.paths(cfg)[0]).read_bytes())["namespace"]
        about = {
            "copy": 1,
            "made": made,
            "namespace": namespace,
            "holds": payload.name,
            "sha256": digest(payload),
            "ledger": sha(text.encode()),
            "watermark": ledger_of(text, namespace).mark,
        }
        new = here / "copy.zip"
        with zipfile.ZipFile(new, "w") as z:
            z.writestr(ABOUT, json.dumps(about, indent=1))
            z.writestr(LEDGER, text)
            z.write(payload, payload.name)
        payload.unlink()
        unpack(new, here, namespace)
        # Room is made only once there is a good copy, and only among those of the same reason. A
        # memory that forgot withdrawals never pushes out the copies that remember them.
        forgotten = behind(cfg)
        if forgotten:
            out["warnings"] = [*out["warnings"], "WITHDRAWALS_FORGOTTEN"]
        elif reason in KEEP:
            for old in copies(folder, reason)[: 1 - KEEP[reason]]:
                old.unlink()
        path = private(folder / (stem + ".zip"))
        install(new, path)
    return {"file": str(path), **out, "watermark": about["watermark"], "encrypted": False}


def dump(data):
    # Cortex uses the order of attributes for the seal of the bundle.
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def genuine(data):
    """Whether its seal covers all it says. Cortex checks the rest when it restores it."""
    said = {k: v for k, v in data.items() if k != "sha256"}
    return MARK.fullmatch(data.get("watermark") or "") and sha(dump(said)) == data.get("sha256")


def digest(path):
    seal = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1 << 20):
            seal.update(block)
    return seal.hexdigest()


def ledger_text(path):
    try:
        return path.read_text("utf-8", errors="replace")
    except FileNotFoundError:
        return ""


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
    path.chmod(0o600)
    return {"records": rows, "warnings": ["OVER_BACKUP_LIMIT"]}


def sealed(path):
    """What a copy says of itself and its ledger, if both match. The notes are not opened."""
    try:
        with zipfile.ZipFile(path) as z:
            about, text = parse(z.read(ABOUT)), z.read(LEDGER).decode()
        ledger = ledger_of(text, about["namespace"])
        whole = about["watermark"] == ledger.mark and about["ledger"] == sha(text.encode())
        need(about["copy"] == 1 and whole and not ledger.broken, "")
        return about, ledger
    except (Stop, *UNREADABLE):
        raise Stop(f"The copy {path.name} is damaged or its parts do not match.") from None


def unpack(path, folder, namespace):
    """Take the notes out of a copy into a private folder and check them against its ledger."""
    made = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    about = ledger = mark = None
    kind = {".json": EXPORT, ".sqlite": DATABASE}.get(path.suffix)
    if not kind:
        about, ledger = sealed(path)
        kind, mark, made = about["holds"], ledger.mark, datetime.fromisoformat(about["made"])
    try:
        need(kind in (EXPORT, DATABASE), "")
        file = folder / f"{uuid4().hex[:6]}-{kind}"
        if about:
            need(about["namespace"] == namespace, "")
            with zipfile.ZipFile(path) as z, z.open(kind) as source, file.open("xb") as target:
                shutil.copyfileobj(source, target, 1 << 20)
            need(digest(file) == about["sha256"], "")
        else:
            shutil.copyfile(path, file)
        if kind == EXPORT:
            data = parse(file.read_bytes())
            need(genuine(data) and data["namespace"] == namespace, "")
            need(not ledger or data["watermark"] in ledger.marks, "")
            mark = mark or data["watermark"]
            found = {r["id"]: r["text"] and sha(r["text"].encode()) for r in data["records"]}
        else:
            found = notes(file, namespace)
        # What the notes say is withdrawn has to be in the ledger as well.
        need(not ledger or {i for i, s in found.items() if s is None} <= set(ledger.ids), "")
    except (Stop, *UNREADABLE):
        raise Stop(f"The copy {path.name} is damaged or its parts do not match.") from None
    return Content(kind, file, found, mark, ledger, made)


def notes(db, namespace):
    """Every note of a database: the digest of its text, or None if it was withdrawn."""
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as con:
        need(con.execute("PRAGMA quick_check").fetchone()[0] == "ok", "The database is damaged.")
        rows = con.execute("SELECT id, text FROM records WHERE namespace=?", (namespace,))
        return {i: None if text is None else sha(text.encode()) for i, text in rows}


# What the profile remembers of its withdrawals


def beside(cfg, namespace):
    """The ledger beside the database and its mirror. Cortex reads both."""
    files = [p for p in (Path(f"{ct.paths(cfg)[1]}.withdrawn"), mirror(cfg)) if p.is_file()]
    return [ledger_of(ledger_text(p), namespace) for p in files]


def mirror(cfg):
    real = os.path.realpath(ct.paths(cfg)[1])
    return Path(cfg["keys"]) / "withdrawn" / (sha(os.fsencode(real)) + ".jsonl")


def sources(cfg, known, namespace):
    """The receipts and copies that remember a withdrawal, and the ledgers of the copies.

    `known` holds the marks already reached: only a copy of 0.6 that is not among them is read whole.
    """
    found, ledgers = [], []
    folder = receipts_of(cfg)
    receipts = [p for p in folder.glob("op-*") if p.suffix in (".json", ".lost")]
    for p in sorted(receipts, key=lambda p: p.stat().st_mtime_ns):
        raw = p.read_bytes()
        if b'"watermark"' not in raw:
            continue
        try:
            row = parse(raw)["receipt"]
            need(MARK.fullmatch(row["watermark"]), "")
            found.append(Source(p, row["watermark"], [r["record_id"] for r in row["retire"]]))
        except (Stop, ValueError, KeyError, TypeError, RecursionError):
            continue
    folder = folder_of(cfg)
    returned = read(private(folder / RETURNED), [])
    for p in copies(folder):
        if p.name in returned:
            continue
        # A copy that is not good says nothing.
        try:
            if p.suffix == ".zip":
                ledger = sealed(p)[1]
                ledgers.append(ledger)
                found.append(Source(p, ledger.mark, ledger.ids))
            elif p.suffix == ".sqlite":
                gone = [i for i, s in notes(p, namespace).items() if s is None]
                found.append(Source(p, None, gone))
            elif tail(p) not in known:
                data = parse(p.read_bytes())
                need(genuine(data), "")
                gone = [w["record_id"] for w in data["withdrawals"]]
                found.append(Source(p, data["watermark"], gone))
        except (Stop, *UNREADABLE):
            continue
    return found, ledgers


def tail(path):
    """The mark at the end of a bare export, without reading all of it."""
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 300))
        said = re.search(rb'"watermark":"(\d+:[0-9a-f]{64})"', stream.read())
    return said and said[1].decode()


def forgotten_by(ledgers, found, exact):
    """The withdrawals that no ledger holds: their identifiers, and how many have none.

    `exact` also wants every mark reached in its order, as Cortex does before it restores.
    """
    have = {i for ledger in ledgers for i in ledger.ids}
    names = list(dict.fromkeys(i for s in found for i in s.ids if i not in have))
    reached = {m for ledger in ledgers for m in ledger.marks}
    loose = {s.mark for s in found if s.mark and s.mark not in reached}
    unnamed = max([int(m.split(":")[0]) for m in loose] + [0]) - len(have) - len(names)
    if exact and unnamed < 1 and loose:
        for ledger in ledgers or [ledger_of("", "")]:
            loose -= set(marks([*ledger.ids, *(i for i in names if i not in ledger.ids)]))
        unnamed = 1 if loose else 0
    return names, max(unnamed, 0)


def behind(cfg):
    """How many withdrawals the copies and receipts hold that the memory no longer knows."""
    namespace = parse(Path(ct.paths(cfg)[0]).read_bytes())["namespace"]
    now = beside(cfg, namespace)
    reached = {m for ledger in now for m in ledger.marks}
    names, unnamed = forgotten_by(now, sources(cfg, reached, namespace)[0], exact=False)
    return len(names) + unnamed


# Recovering


def restore(file=None, returning=None):
    """Recover the Cortex that Savia2 keeps. The current files are set aside, never deleted.

    Every withdrawal the profile knows of has to be in a ledger, or it stops. `returning`, also
    written as COPY:returning=ID,ID, names the ones that the person accepts to see again.
    """
    with lock():
        entry = brains.entry(brains.current())
        need(entry["kind"] == "own", "Only for the Cortex kept by Savia2. Use its own procedure.")
        cfg = ct.own(brains.current(), check=False)
        namespace, folder = ct.OWN["namespace"], folder_of(cfg)
        untold = put_back(cfg)
        name, _, said = (file or "").partition(":returning=")
        if said:
            returning = said.split(",")
        if name:
            candidates = [private(folder / Path(name).name)]
        else:
            candidates = sorted(copies(folder), key=lambda p: p.stat().st_mtime_ns, reverse=True)
        need(candidates and candidates[0].is_file(), "There is no copy to recover.")
        with work(Path(cfg["dir"])) as here:
            source, content, passed = choose(candidates, here, namespace)
            text, forgotten = withdrawals(cfg, source, content, namespace, returning)
            stage = rebuild(cfg, here / "stage", content, text, namespace)
            # Before the change: no receipt may speak of a note that is no longer there.
            lost = forget(cfg, content.made, stage, untold)
            try:
                aside = swap(cfg, stage)
            except BaseException:
                put_back(cfg)
                raise
        accept(folder, forgotten)
        out = {
            "restored_from": source.name,
            "copy_made": content.made.isoformat(timespec="minutes"),
            "operations_after_the_copy": lost,
            "set_aside": aside,
        }
        if passed:
            out["passed_over"] = passed
        if returning:
            out["returned"] = returning
        out.update(ct.status(ct.configuration()))
        # The last step: until here, the next recovery counts again what this one lost.
        (receipts_of(cfg) / RECOVERING).unlink(missing_ok=True)
        return out


def choose(candidates, folder, namespace):
    """The latest good copy, and the ones that were not. A copy asked by name has no substitute."""
    passed = []
    for p in candidates:
        try:
            return p, unpack(p, folder, namespace), passed
        except Stop:
            if len(candidates) == 1:
                raise
            passed.append(p.name)
    raise Stop("No copy is good: each one is damaged or its parts do not match.")


def withdrawals(cfg, source, content, namespace, returning):
    """The ledger to recover with: everything the ledgers of the profile hold."""
    now = beside(cfg, namespace)
    reached = {m for ledger in now for m in ledger.marks}
    found, ledgers = sources(cfg, reached, namespace)
    if content.ledger:
        ledgers.append(content.ledger)
    ledgers += now
    names, unnamed = forgotten_by(ledgers, found, exact=True)
    # A line cut short withdrew something. It counts unless another ledger has it whole.
    have = {i for ledger in ledgers for i in ledger.ids}
    for line in {line for ledger in now for line in ledger.broken}:
        ident = re.search(r'"id":"([^"]+)"', line)
        unnamed += not (ident and ident[1] in have)
    missing = [*names, *(["unnamed"] if unnamed else [])]
    live = Path(ct.paths(cfg)[1] + ".withdrawn")
    if sorted(returning or []) != sorted(missing):
        need(missing, "No withdrawal is missing. Repeat it without `returning`.")
        raise Stop(
            f"Nothing was changed. {len(names) + unnamed} withdrawal(s) are in no ledger, neither "
            f"beside the database nor in the copies: {', '.join(names) or 'they cannot be named'}. "
            f"Put the current {live.name} back in {live.parent} and repeat it. Only if the person "
            "accepts that these notes may come back: "
            f"./savia memory restore {source.name}:returning={','.join(missing)}"
        )
    holds = [x for x in ledgers if content.mark in x.marks] if content.mark else ledgers
    need(
        holds or not content.mark or content.mark.startswith("0:"),
        f"Nothing was changed. This copy has no ledger of its own and names withdrawals that no "
        f"ledger holds. Put the current {live.name} back in {live.parent} and repeat it.",
    )
    first = max(holds, key=lambda x: len(x.ids), default=None)
    text = merged([first, *ledgers] if first else ledgers)
    return text, [s for s in found if missing and lacks(s, ledgers)]


def merged(ledgers):
    """One ledger with what all of them say, each note in the place of its first line."""
    notes = {}
    for ledger in ledgers:
        for row in ledger.rows:
            # A text may also have the marks of other bases that were joined to this one.
            held = notes.setdefault((row["namespace"], row["id"]), {})
            held.setdefault((says(row), row.get("mark_namespace")), row)
    lines = []
    for held in notes.values():
        # What says most prevails: a note replaced first and withdrawn later is withdrawn.
        most = max(weight for weight, _ in held)
        lines += [row for (weight, _), row in held.items() if weight == most]
    return "".join(dump(row).decode() + "\n" for row in lines)


def lacks(source, ledgers):
    have = {i for ledger in ledgers for i in ledger.ids}
    reached = any(source.mark in ledger.marks for ledger in ledgers)
    return not set(source.ids) <= have or bool(source.mark and not reached)


def rebuild(cfg, stage, content, text, namespace):
    """The recovered base, whole and checked, in a folder apart."""
    keys = stage / "state"
    keys.mkdir(mode=0o700, parents=True)
    current = Path(cfg["keys"]) / "withdrawal.key"
    if current.is_file():
        shutil.copy2(current, keys)
    apart = {**cfg, "dir": str(stage), "keys": str(keys)}
    save(stage / "scope.json", ct.OWN)
    db = Path(ct.paths(apart)[1])
    ledger = ledger_of(text, namespace)
    Path(f"{db}.withdrawn").write_text(text, "utf-8")
    Path(f"{db}.withdrawn").chmod(0o600)
    if content.kind == EXPORT:
        ct.restore(apart, content.file.read_bytes(), ledger.mark)
    else:
        content.file.chmod(0o600)
        content.file.rename(db)
        erase(apart, notes(db, namespace), ledger.withdrawn)
    ct.status(apart)
    settle(db)
    got = notes(db, namespace)
    # A database keeps the text that was replaced after its copy, and Cortex hides it by its ledger.
    gone = set(ledger.ids) if content.kind == EXPORT else ledger.withdrawn
    want = {i: None if i in gone else s for i, s in content.notes.items()}
    # Erasing a source in a database also withdraws what derives from it.
    same = got == want or (
        content.kind == DATABASE
        and set(got) == set(want)
        and all(s in (want[i], None) for i, s in got.items())
    )
    need(same, "The recovered base does not match its copy. Your files were left as they were.")
    return stage


def erase(cfg, held, gone):
    """A database file still holds the texts withdrawn after it was copied."""
    late = [i for i, text in held.items() if text and i in gone]
    for n in range(0, len(late), 200):
        retire = [
            {
                "record_id": i,
                "expected_version": 1,
                "reason": "Withdrawn before this recovery",
                "idempotency_key": f"s2-restore-{i}",
            }
            for i in late[n : n + 200]
        ]
        ct.invoke(cfg, "batch", {"schema_version": 1, "observe": [], "retire": retire})


def settle(db):
    """Bring into the database file what its journal still holds. False if it is too damaged."""
    try:
        with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True, timeout=2)) as con:
            con.execute("SELECT count(*) FROM sqlite_master").fetchone()
            need(not con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0], BUSY)
    except sqlite3.Error as e:
        need("locked" not in str(e) and "busy" not in str(e), BUSY)
        return False
    return True


BUSY = "Nothing was changed. " + ct.ADVICE["DATABASE_BUSY"]


def swap(cfg, stage):
    """Change the base in one step. Until then the former one is whole, and a copy of it is kept."""
    d, db = Path(cfg["dir"]), Path(ct.paths(cfg)[1])
    ledger = Path(f"{db}.withdrawn")
    journals = [Path(f"{db}{end}") for end in ("-wal", "-shm", "-journal")]
    aside = d / ("damaged-" + uuid4().hex[:8])
    with turn(cfg, db):
        if db.exists():
            settle(db)
        aside.mkdir(mode=0o700)
        try:
            for p in (db, *journals):
                if p.exists():
                    try:
                        os.link(p, aside / p.name)
                    except OSError:
                        shutil.copy2(p, aside / p.name)
            if ledger.exists():
                # Cortex refuses a ledger with a second hard link.
                shutil.copy2(ledger, aside / ledger.name)
            if not (d / "scope.json").exists():
                save(d / "scope.json", ct.OWN)
            if not (d / ".created").exists():
                save(d / ".created", {"created": utc()})
            # The new ledger holds all that the former one held, so it also serves the former base.
            install(stage / ledger.name, ledger)
            for p in journals:
                p.unlink(missing_ok=True)
            install(stage / db.name, db)
        except BaseException:
            # Nothing was taken away yet, so there is nothing to keep apart.
            if all((d / p.name).exists() for p in aside.iterdir()) and (stage / db.name).exists():
                shutil.rmtree(aside, ignore_errors=True)
            raise
    if any(aside.iterdir()):
        return str(aside)
    aside.rmdir()
    return None


@contextmanager
def turn(cfg, db):
    """The lock that every Cortex command respects. One left by a dead process is taken over."""
    path = Path(f"{db}.restore-lock")
    if path.exists():
        busy = ct.diagnose(cfg) == "RESTORE_IN_PROGRESS"
        need(not busy, "Nothing was changed. " + ct.ADVICE["RESTORE_IN_PROGRESS"])
        path.unlink(missing_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        path.unlink(missing_ok=True)


def receipts_of(cfg):
    return home() / "receipts" / space(cfg)


def forget(cfg, limit, stage, untold):
    """Notes saved after the copy are gone. Without their receipts they can be saved again.

    What is being forgotten is written down first, with the file that is about to be the base.
    """
    folder, after = receipts_of(cfg), limit.timestamp()
    dates = {p.stem: p.stat().st_mtime for p in folder.glob("op-*.json")}
    late = {name: date for name, date in dates.items() if date > after}
    new = Path(ct.paths({**cfg, "dir": str(stage)})[1]).stat().st_ino
    save(folder / RECOVERING, {"base": new, "receipts": late, "untold": untold})
    for name in late:
        (folder / f"{name}.json").rename(folder / f"{name}.lost")
    return len({*late, *(name for name, date in untold.items() if date > after)})


def put_back(cfg):
    """Settle a recovery that did not end. If the base did not change, its receipts come back.

    If it did, they stay lost. Returns the ones that no answer has told of yet, with their dates.
    """
    folder = receipts_of(cfg)
    path, db = folder / RECOVERING, Path(ct.paths(cfg)[1])
    cut = read(path)
    if cut is None:
        return {}
    untold = cut["untold"]
    if db.exists() and db.stat().st_ino == cut["base"]:
        untold = {**untold, **cut["receipts"]}
    else:
        for name in cut["receipts"]:
            lost, kept = folder / f"{name}.lost", folder / f"{name}.json"
            # An older recovery may have left a lost one with the same name.
            if lost.exists() and not kept.exists():
                lost.rename(kept)
    if untold:
        save(path, {"base": None, "receipts": {}, "untold": untold})
    else:
        path.unlink()
    return untold


def accept(folder, forgotten):
    """The person accepted that these withdrawals no longer count. They are not asked again."""
    old = []
    for s in forgotten:
        # The receipt may have been renamed as lost meanwhile.
        for p in (s.path, s.path.with_suffix(".lost")):
            if s.path.name.startswith("op-") and p.exists():
                p.rename(p.with_suffix(".returned"))
        if not s.path.name.startswith("op-"):
            old.append(s.path.name)
    if old:
        path = folder / RETURNED
        save(path, sorted({*read(path, []), *old}))
