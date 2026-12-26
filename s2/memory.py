"""Cortex maintenance through its native contract. Keeps no second copy of the notes."""

import hmac
import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from . import transport as ct
from .base import (
    Stop,
    encode,
    home,
    line,
    lock,
    need,
    private,
    read,
    save,
    sha,
    utc,
    write_bytes,
)


def rid(value):
    need(type(value) is str and re.fullmatch(r"[a-z0-9A-Z._-]{1,128}", value), "Invalid reference.")
    return value


def instant(raw=None):
    if raw is None:
        dt = datetime.now(timezone.utc)
    else:
        need(
            isinstance(raw, str)
            and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,3})?Z", raw),
            "Give a UTC date and time with Z, for example 2026-12-25T12:00:00Z.",
        )
        dt = datetime.fromisoformat(raw[:-1] + "+00:00")
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def space(cfg):
    return sha(encode([ct.paths(cfg)[1], cfg["scope"]]))


def get_all(cfg, idents):
    """Read several records in one engine start. MCP reads stay one by one."""
    ids = [rid(i) for i in idents]
    if cfg["mcp"]:
        rows, w = [], []
        for ident in ids:
            row, more = ct.invoke(cfg, "get", {"record_id": ident})
            rows.append(row)
            w += more
    else:
        rows, w = ct.invoke(cfg, "get", [{"record_id": i} for i in ids])
    need(len(rows) == len(ids), "Cortex returned another number of records.")
    for ident, row in zip(ids, rows):
        need(
            row["record_id"] == ident and type(row["version"]) is int,
            "Cortex returned another reference.",
        )
        if row["withdrawn_at"] is not None:
            row["text"] = None
    return rows, w


def get(cfg, ident):
    rows, w = get_all(cfg, [ident])
    return rows[0], w


def references(ids):
    """A task stores references only. They are revalidated at every transition."""
    if not ids:
        return []
    need(len(ids) <= 3 and len(set(ids)) == len(ids), "Choose up to three different references.")
    cfg = ct.configuration()
    refs = []
    rows, w = get_all(cfg, ids)
    for ident, row in zip(ids, rows):
        need(
            row["text"] is not None and not w,
            "Source withdrawn or with warnings. Rethink the task.",
        )
        refs.append(
            {
                "id": ident,
                "scope": space(cfg),
                "version": row["version"],
                "digest": sha(encode([space(cfg), row])),
            }
        )
    return refs


def view(ident, offset=0, limit=1200):
    need(0 <= offset <= 65536 and 1 <= limit <= 5000, "Range out of bounds.")
    row, w = get(ct.configuration(), ident)
    if row["text"] is None:
        return {"id": ident, "version": row["version"], "state": "withdrawn", "warnings": w}
    text = row.pop("text")
    need(offset <= len(text), "Start is past the end of the text.")
    return {
        "data": row,
        "untrusted_text": text[offset : offset + limit],
        "warnings": w,
        "next": offset + limit if len(text) > offset + limit else None,
    }


def search(query, limit=3, rank=False):
    need(1 <= limit <= 5, "Ask for one to five results.")
    cfg = ct.configuration()
    query = line(query, 300)
    if cfg["local"] and not Path(ct.paths(cfg)[1]).exists():
        return {"state": "new", "references": [], "truncated": False, "warnings": []}
    info, w = ct.invoke(
        cfg,
        "find" if rank else "search",
        {"query": query, "limit": limit},
    )
    return {
        "references": [
            {k: item[k] for k in ("record_id", "version", "source_ref", "observed_at")}
            for item in info["hits"][:limit]
        ],
        "truncated": info.get("truncated"),
        "warnings": w,
    }


def text_field(s, limit):
    s = line(s, limit)
    need(len(s.encode()) <= limit, "Over the byte limit of Cortex.")
    return s


def normalize(notes):
    need(type(notes) is list and len(notes) <= 10, "A batch takes up to ten notes.")
    result = []
    for item in notes:
        need(
            type(item) is dict and {"text", "source"} <= set(item) <= {"text", "source", "date"},
            "Each item needs text and source. The date is optional.",
        )
        item = {
            "text": text_field(item["text"], 65536),
            "source_ref": text_field(item["source"], 1024),
            "observed_at": instant(item["date"]) if item.get("date") is not None else None,
        }
        need(item not in result, "Repeated note in the batch.")
        result.append(item)
    return result


def key_for(cfg):
    # Local deduplication key, independent of the withdrawal keys of Cortex.
    p = private(home() / "receipts" / space(cfg) / "key.json")
    if not p.exists():
        need(
            not p.parent.exists() or not any(p.parent.glob("op-*.json")),
            "The deduplication key is missing.",
        )
        save(p, secrets.token_hex(32))
    key = bytes.fromhex(read(p))
    return lambda v: hmac.digest(key, encode(v), "sha256").hex()


def check(cfg, result, body):
    sides = ("observe", "retire")
    for side in sides:
        need(len(result[side]) == len(body[side]), "The batch lacks some receipts.")
    docs, warnings = get_all(cfg, [row["record_id"] for side in sides for row in result[side]])
    docs = iter(docs)
    for side in sides:
        for row, item in zip(result[side], body[side]):
            doc = next(docs)
            need(
                row["receipt"] and doc["version"] == row["version"],
                "The version in the receipt is no longer current.",
            )
            if side == "observe":
                need(
                    row["state"] == "active" and doc["text"] is not None,
                    "This note was already withdrawn. It is not put back.",
                )
                need(
                    all(item[k] == doc[k] for k in ("source_ref", "observed_at", "text")),
                    "Reading it back gave something else. Check Cortex.",
                )
            else:
                need(
                    row["record_id"] == item["record_id"]
                    and row["state"] == "withdrawn"
                    and doc["text"] is None
                    and doc["withdrawn_at"],
                    "Withdrawal not verified.",
                )
    return warnings


def change(notes, ident=None, version=None, reason=None, reconcile=False):
    observations = normalize(notes)
    retire = []
    if ident is not None:
        need(
            type(version) is int and 1 <= version <= 2**53 - 1 and len(observations) <= 1,
            "Use the version you read and at most one replacement.",
        )
        retire = [
            {
                "record_id": rid(ident),
                "expected_version": version,
                "reason": text_field(reason, 1024),
            }
        ]
    need(observations or retire, "Empty operation.")
    with lock():
        cfg = ct.configuration()
        need(not cfg["read_only"], "Read-only profile.")
        if cfg["local"] and not Path(ct.paths(cfg)[1]).exists():
            ct.init(cfg)
        digest = key_for(cfg)
        op = digest([observations, retire])
        path = home() / "receipts" / space(cfg) / ("op-" + op + ".json")
        prev = read(path)
        if prev is None:
            need(not reconcile, "There is no identical operation to reconcile in this destination.")
            prev = {"operation": op, "date": instant(), "state": "pending"}
        elif prev["state"] != "verified":
            need(
                reconcile,
                "Earlier operation unconfirmed. Check the destination and repeat it exactly with --reconcile.",
            )
        body = {"schema_version": 1, "observe": [], "retire": []}
        for kind, items in (("observe", observations), ("retire", retire)):
            for idx, entry in enumerate(items):
                data = dict(entry, idempotency_key="s2-" + digest([op, kind, idx]))
                if kind == "observe" and data["observed_at"] is None:
                    data["observed_at"] = prev["date"]
                body[kind].append(data)
        cached = "receipt" in prev
        if not cached:
            if ident and not reconcile:
                old, w = get(cfg, ident)
                need(
                    old["text"] is not None and old["version"] == version and not w,
                    "Record withdrawn, with warnings or at an old version. Read it again.",
                )
                need(
                    not observations or old["text"] != observations[0]["text"],
                    "A correction must bring new content.",
                )
            save(path, prev)
            try:
                result, w = ct.invoke(cfg, "batch", body)
            except Stop as exc:
                if str(exc).startswith("Cortex · "):
                    prev.update(state="unconfirmed", warning=str(exc))
                    save(path, prev)
                raise
            prev.update(receipt=result, warnings=w, state="applied_unverified")
            prev.pop("warning", None)
            save(path, prev)
        warnings = check(cfg, prev["receipt"], body)
        if prev["state"] != "verified":
            prev.update(state="verified", verified_at=utc())
            save(path, prev)
        return {
            "operation": op,
            "verified": True,
            "already_recorded": cached,
            **prev["receipt"],
            "warnings": list(dict.fromkeys(prev["warnings"] + warnings)),
        }


def history(limit=10):
    cfg = ct.configuration()
    folder = private(home() / "receipts" / space(cfg))
    rows = sorted(folder.glob("op-*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return [read(p) for p in rows[:limit]]


def backup():
    with lock():
        cfg = ct.configuration()
        bundle, w = ct.invoke(cfg, "export", {})
        need(
            bundle.get("schema_version") == 2 and bundle.get("watermark"),
            "Export without a withdrawal mark.",
        )

        # Cortex uses the order of attributes for the seal of the bundle.
        def dump(x):
            return json.dumps(
                x, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            ).encode()

        need(
            sha(dump({k: v for k, v in bundle.items() if k != "sha256"})) == bundle["sha256"],
            "The seal of the Cortex bundle does not match.",
        )
        path = home() / "backups" / space(cfg) / (uuid4().hex + ".json")
        write_bytes(path, dump(bundle) + b"\n")
        return {
            "file": str(path),
            "records": len(bundle["records"]),
            "seal": bundle["sha256"],
            "watermark": bundle["watermark"],
            "warnings": w,
            "encrypted": False,
            "note": "Keep the current journals and the withdrawal key as well.",
        }
