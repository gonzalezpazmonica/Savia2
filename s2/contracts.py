"""What Savia2 needs from each component, written as a rehearsal with synthetic data.

These checks are the whole coupling. A component may change anything else.
"""

from pathlib import Path

from . import components, copies, open_catalog
from . import transport as ct
from .base import Stop, encode, need, sha


def catalog(repo):
    with components.sandbox() as tmp:
        cfg = {
            "repo": str(repo),
            "offline": True,
            "env": {"CAPABILITY_DATA": str(tmp), "SAVIA_WORKSPACE": str(tmp / "savia")},
        }
        known = open_catalog.cards(cfg)
        need(known, "it has no active Capabilities")
        ident = next((i for i, c in known.items() if not c.get("origin")), next(iter(known)))
        hits, _ = open_catalog.ranked(cfg, known[ident]["purpose"][:200], 5)
        need(hits, "search returns nothing")
        need(ident in open_catalog.run(cfg, "map", "--", ident), "the map does not find an item")
        need(open_catalog.fingerprint(cfg, known[ident]), "an item cannot be pinned")
        text = open_catalog.run(cfg, "load", "--brief", "--", ident)
        need(len(text) > 80, "a method cannot be loaded")
        return {"capabilities": len(known), "tools": tools(lambda: open_catalog.server(cfg))}


def tools(opening):
    """Extra tools are a gain, never a condition."""
    try:
        with opening() as s:
            return sorted(t["name"] for t in s.tools())
    except (Stop, OSError, ValueError, KeyError, TypeError):
        return []


def cortex(repo):
    """The edition in use writes; the candidate must understand it and keep its withdrawals."""
    current = components.state()["in_use"].get("cortex")
    writer = current["path"] if current else str(repo)
    with components.sandbox() as tmp:
        cfg = ct.synthetic(tmp, writer)
        (tmp / "scope.json").write_bytes(encode({"principal": "rehearsal", "namespace": "test"}))
        ct.invoke(cfg, "init", {})
        old = ct.invoke(cfg, "batch", batch(["The parsley is green.", "The kettle is red."]))[0]
        green, red = (r["record_id"] for r in old["observe"])
        cfg["repo"] = str(repo)
        # Reads use the adapter, which is faster. If its inside changed, the public MCP server serves.
        for mcp in (False, True):
            cfg["mcp"] = mcp
            try:
                reading(cfg, green)
                break
            except (Stop, KeyError, TypeError):
                if mcp:
                    raise
        new = ct.invoke(cfg, "batch", batch(["The parsley is dry."], [(red, 1)]))[0]
        need(new["observe"][0]["state"] == "active", "a new note is not active")
        need(new["retire"][0]["state"] == "withdrawn", "a withdrawal does not take effect")
        rows, _ = ct.records(cfg, [red, new["observe"][0]["record_id"]])
        need(rows[0]["text"] is None and rows[1]["text"], "a withdrawn note can still be read")
        # A tool is kept again on purpose when its note is refused for this.
        back = batch(["The kettle is red."])
        back["observe"][0]["idempotency_key"] = "again"
        need(
            refusal("WITHDRAWN_BEFORE", ct.invoke, cfg, "batch", back),
            "a withdrawn text is not refused as such",
        )
        need(not ct.invoke(cfg, "search", {"query": "kettle", "limit": 3})[0]["hits"], "search")
        history = correcting(cfg)
        bundle = ct.invoke(cfg, "export", {"history": True})[0]
        whole = len(bundle["records"]) == (5 if history else 4)
        need(bundle.get("watermark") and whole, "the export is incomplete")
        apart = copying(cfg, bundle)
        for kept in (bundle, ct.invoke(apart, "export", {"history": True})[0]):
            said = BEFORE.encode() in copies.dump(kept)
            need(said, "a copy loses what a note said before it was corrected")
        return {"mcp": cfg["mcp"], "tools": tools(lambda: ct.server(cfg))}


def reading(cfg, ident):
    rows, _ = ct.records(cfg, [ident])
    need(rows[0]["text"] == "The parsley is green." and rows[0]["version"] == 1, "read")
    for op in ("search", "find"):
        hits = ct.invoke(cfg, op, {"query": "parsley", "limit": 3})[0]["hits"]
        need(hits[0]["record_id"] == ident, f"{op} does not find a note")
    found = ct.recall(cfg, [("search", "parsley")], 3)
    need(found["records"][0]["text"], "recall returns no text")
    # A note that is not there must not pass for a memory that does not answer.
    need(refusal("NOT_FOUND", ct.records, cfg, [ident + "-none"]), "a missing note is not told")
    # The start searches up to fifty at a time and says whether something was left out.
    for query, limit, more in (("The", 1, True), ("parsley", 50, False)):
        said = ct.invoke(cfg, "search", {"query": query, "limit": limit})[0]
        need(said.get("truncated") is more, "search does not say whether it left hits out")
    if not cfg["mcp"]:
        # Beyond that window the adapter reads the export, which the MCP server does not offer.
        asked = {"queries": [["search", "The"]], "limit": 1, "whole": 1}
        whole = ct.invoke(cfg, "recall", asked)[0].get("whole", [])
        need(ident in [r["record_id"] for r in whole] and len(whole) == 2, "no reading in full")


BEFORE = "The cup is blue."


def correcting(cfg):
    """Whether this edition can correct a note as Cortex does, which keeps what it said before.

    Savia2 corrects otherwise, but its copies hold everything that the memory has.
    """
    old = ct.invoke(cfg, "batch", batch([BEFORE]))[0]["observe"][0]
    new = batch(["The cup is white."])
    new["observe"][0]["replaces"] = [{"record_id": old["record_id"], "expected_version": 1}]
    try:
        ct.invoke(cfg, "batch", new)
    except Stop as e:
        need("INVALID_INPUT" in str(e), f"a note cannot be corrected. {e}")
        return False
    return True


def refusal(code, call, *args):
    """Whether the call fails with this code. Savia2 decides by it."""
    try:
        call(*args)
    except Stop as e:
        return code in str(e)
    return False


def copying(cfg, bundle):
    """What copies.py knows of the files of Cortex, to copy them and to recover from a copy."""
    db, mirror = Path(ct.paths(cfg)[1]), copies.mirror(cfg)
    need(mirror.is_file(), "the mirror of the withdrawal ledger is not where it was")
    text = copies.ledger_text(Path(f"{db}.withdrawn"))
    for ledger in (copies.ledger_of(text, "test"), *copies.beside(cfg, "test")):
        same = not ledger.broken and ledger.mark == bundle["watermark"]
        need(same, "the withdrawal ledger does not give the mark of the export")
    need(copies.genuine(bundle), "the seal of the export is another")
    held = {r["id"]: r["text"] and sha(r["text"].encode()) for r in bundle["records"]}
    need(copies.notes(db, "test") == held, "the database does not hold the notes as before")
    # An export builds a base elsewhere, with its ledger and the key.
    apart = {**cfg, "dir": f"{cfg['dir']}/apart"}
    scope, new = map(Path, ct.paths(apart))
    new.parent.mkdir(mode=0o700)
    scope.write_bytes(Path(ct.paths(cfg)[0]).read_bytes())
    Path(f"{new}.withdrawn").write_text(text, "utf-8")
    try:
        ct.restore(apart, copies.dump(bundle), bundle["watermark"])
    except Stop as e:
        raise Stop(f"an export cannot recover the notes. {e}") from None
    need(copies.notes(new, "test") == held, "an export does not recover the notes")
    with copies.turn(cfg, db):
        try:
            ct.invoke(cfg, "status", {})
        except Stop as e:
            respected = str(e).startswith("Cortex · RESTORE_IN_PROGRESS")
        else:
            respected = False
    need(respected, "the lock of a recovery is not respected")
    return apart


def batch(texts, retire=()):
    when = "2026-01-01T00:00:00.000Z"
    return {
        "schema_version": 1,
        "observe": [
            {"text": t, "source_ref": "rehearsal", "observed_at": when, "idempotency_key": "k" + t}
            for t in texts
        ],
        "retire": [
            {
                "record_id": i,
                "expected_version": v,
                "reason": "rehearsal",
                "idempotency_key": "r" + i,
            }
            for i, v in retire
        ],
    }


CHECK = {"catalog": catalog, "cortex": cortex}
