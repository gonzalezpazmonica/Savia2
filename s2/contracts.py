"""What Savia2 needs from each component, written as a rehearsal with synthetic data.

These checks are the whole coupling. A component may change anything else.
"""

import os
import subprocess
from contextlib import closing
from pathlib import Path

from . import components, copies, open_catalog
from . import transport as ct
from .base import Stop, encode, need, sha

# How the rehearsal of a gain can fail. None of these may refuse the edition.
NO_GAIN = (Stop, OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired)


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
    except NO_GAIN:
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
        if not cfg["mcp"]:
            # The adapter works this out with the marks of the edition. A wrong answer would let a
            # withdrawn phrase come back, and so would no answer at all.
            asked = {"queries": [], "limit": 1}
            asked["withdrawn"] = ["The kettle is red.", "The parsley is green."]
            told = ct.invoke(cfg, "recall", asked)[0]["withdrawn"]
            need(told is not None, "it does not tell what was withdrawn")
            need(told == [True, False], "it tells wrongly what was withdrawn")
        need(not ct.invoke(cfg, "search", {"query": "kettle", "limit": 3})[0]["hits"], "search")
        corrected = correcting(cfg)
        bundle = ct.invoke(cfg, "export", {"history": True})[0]
        whole = len(bundle["records"]) == (5 if corrected else 4)
        need(bundle.get("watermark") and whole, "the export is incomplete")
        apart = copying(cfg, bundle)
        for kept in (bundle, ct.invoke(apart, "export", {"history": True})[0]):
            said = BEFORE.encode() in copies.dump(kept)
            need(said, "a copy loses what a note said before it was corrected")
        # After the copies: a text that they lose is missed here too, and they say it better.
        if not cfg["mcp"]:
            concluding(str(repo))
        found = not cfg["mcp"] and fields(str(repo))
        same = public(str(repo), cfg["mcp"], found)
        out = {"mcp": cfg["mcp"], "tools": tools(lambda: ct.server(cfg)), "fields": found}
        # Both are used together with the fields and with `cortex read`.
        kept, told = (same and found and gain(str(repo)) for gain in (history, where))
        return {**out, "read": same, "history": kept, "where": told}


# Only the store of Cortex takes a claim: its commands offer none.
CONCLUDE = """
import {pathToFileURL} from 'node:url'
import {join} from 'node:path'
const [src, scope, db, ...ids] = process.argv.slice(1)
const load = name => import(pathToFileURL(join(src, name+'.ts')).href)
const {loadIdentity} = await load('identity')
const {Store} = await load('store')
const store = new Store(db)
const support = ids.map((record_id, n) => ({record_id, ...(n && {derived_from: ids[n-1]})}))
store.execute(loadIdentity(scope).scope, 'claim_add',
  {statement: 'So it is.', support, idempotency_key: 'rehearsal'})
store.close()
"""


def concluding(repo):
    """Whether all that leaves with a note because it was concluded from it can be told: at any
    depth, with what each conclusion said before. Without it, what was withdrawn would come back.
    Asked of the adapter, for when a memory cannot be compared before and after. Not of an edition
    read through its server.
    """
    with components.sandbox() as tmp:
        cfg = ct.synthetic(tmp, repo)
        (tmp / "scope.json").write_bytes(encode({"principal": "rehearsal", "namespace": "test"}))
        ct.invoke(cfg, "init", {})

        def noted(text, *replaced):
            sent = batch([text])
            if replaced:
                sent["observe"][0]["replaces"] = [
                    {"record_id": i, "expected_version": 1} for i in replaced
                ]
            return ct.invoke(cfg, "batch", sent)[0]["observe"][0]["record_id"]

        source, jar, lid = (noted(t) for t in ("The fig is ripe.", "The jar was full.", "A lid."))
        texts = ["A lid."]
        try:
            jar = noted("The jar is full.", jar)
            texts += ["The jar is full.", "The jar was full."]
        except Stop as e:
            # An edition without history: a note has no earlier text to lose.
            need("INVALID_INPUT" in str(e), f"a note cannot be corrected. {e}")
            texts += ["The jar was full."]
        cmd = [*ct.node(), "--input-type=module", "-e", CONCLUDE, str(Path(repo) / "src")]
        done = subprocess.run(
            [*cmd, *ct.paths(cfg), source, jar, lid],
            env=ct.environment(cfg),
            capture_output=True,
            timeout=18,
        )
        if done.returncode:
            # An edition that holds no claims concludes nothing.
            with closing(ct.connect(Path(ct.paths(cfg)[1]), "ro")) as con:
                held = con.execute("SELECT 1 FROM sqlite_schema WHERE name LIKE '%claim%'")
                need(not held.fetchone(), "it cannot be checked what is concluded from a note")
            return
        need(sorted(ct.concluded(cfg, [source])) == sorted(texts), "it does not tell conclusions")


def where(repo):
    """Whether it says where the default memory of the person is, and only looks. A gain."""
    with components.sandbox() as tmp:
        main, before = tmp / "main", {k: os.environ.get(k) for k in ct.LOCATED}
        edition = {"repo": repo, "where": True}
        try:
            os.environ.update(CORTEX_HOME=str(main), CORTEX_STATE_DIR=str(tmp / "state"))
            found = ct.where(edition)
            need(not found["exists"] and not found["lost"] and not main.exists(), "it creates")
            cfg = {**ct.synthetic(main, repo), "keys": found["keys"]}
            main.mkdir(mode=0o700)
            scope = encode({"principal": "rehearsal", "namespace": "test"})
            (main / "scope.json").write_bytes(scope)
            ct.invoke(cfg, "init", {})
            found = ct.where(edition)
            need(found["exists"], "it does not see the memory")
            need([found["scope_file"], found["database"]] == ct.paths(cfg), "another place")
            need(found["keys"] == str(tmp / "state"), "another state folder")
            need(all((Path(repo) / f).is_file() for f in INSTALLS), "it cannot create or join")
        except NO_GAIN:
            return False
        finally:
            for k, v in before.items():
                os.environ.pop(k, None) if v is None else os.environ.update({k: v})
    return True


# The commands of Cortex that the person is offered: to create the default memory and to join another.
INSTALLS = ("scripts/install_local.sh", "scripts/join_stores.ts")


def history(repo):
    """Whether a note can replace several, which stay as its history until it is withdrawn, also in
    a copy. A gain, never a condition: without it, correcting erases the old text as before.
    """
    with components.sandbox() as tmp:
        cfg = {**ct.synthetic(tmp, repo), "read": True, "history": True}
        (tmp / "scope.json").write_bytes(encode({"principal": "rehearsal", "namespace": "test"}))

        def versions(ident):
            found = ct.invoke(cfg, "history", {"record_id": ident})[0]["versions"]
            return sorted((v["state"], v["text"]) for v in found)

        try:
            ct.invoke(cfg, "init", {})
            rows = ct.invoke(cfg, "batch", batch(["The fig is ripe.", "The kettle is red."]))[0]
            olds = [r["record_id"] for r in rows["observe"]]
            sent = batch(["The fig is dry."])
            targets = [{"record_id": i, "expected_version": 1} for i in olds]
            sent["observe"][0]["replaces"] = targets
            done = ct.invoke(cfg, "batch", sent)[0]
            new = done["observe"][0]["record_id"]
            need(done["observe"][0]["state"] == "active", "the new note is not active")
            again = ct.invoke(cfg, "batch", sent)[0]["observe"][0]["record_id"]
            need(again == new, "asked again, it is not the same note")
            for row in ct.standing(cfg, olds):
                need((row["status"], row["replaced_by"]) == ("replaced", new), "it is not linked")
            need(ct.standing(cfg, [new])[0]["earlier_versions"] == 2, "they are not counted")
            rows = ct.records(cfg, olds)[0]
            need(all(r["text"] is None and r["version"] == 2 for r in rows), "they are current")
            texts = [("replaced", "The fig is ripe."), ("replaced", "The kettle is red.")]
            need(versions(new) == [("current", "The fig is dry."), *texts], "a text is lost")
            back = batch(["The fig is ripe."])
            back["observe"][0]["idempotency_key"] = "again"
            ct.invoke(cfg, "batch", back)
            copying(cfg, ct.invoke(cfg, "export", {})[0])
            ct.invoke(cfg, "batch", batch([], [(new, 1)]))
            need(versions(new) == [], "a withdrawal leaves the earlier versions")
            back = batch(["The kettle is red."])
            back["observe"][0]["idempotency_key"] = "once more"
            need(refusal("WITHDRAWN_BEFORE", ct.invoke, cfg, "batch", back), "it comes back")
        except NO_GAIN:
            return False
    return True


def public(repo, mcp, has_fields):
    """Whether it offers `cortex read` with its `start`, and reads the same notes the same way.
    A gain, never a condition: without it, the adapter or the MCP server reads.
    """
    with components.sandbox() as tmp:
        old = {**ct.synthetic(tmp, repo), "mcp": mcp}
        new = {**old, "read": True}
        (tmp / "scope.json").write_bytes(encode({"principal": "rehearsal", "namespace": "test"}))
        try:
            ct.invoke(old, "init", {})
            sent = batch(["The fig is ripe.", "The fig is sour.", "The fig is gone."])
            if has_fields:
                sent["observe"][0].update(kind="fact", project="one")
            rows = ct.invoke(old, "batch", sent)[0]["observe"]
            ripe, sour, gone = (r["record_id"] for r in rows)
            ct.invoke(old, "batch", batch([], [(gone, 1)]))
            keys = (*ct.SEEN, "text", "kind", "project")

            def seen(found):
                return {r["record_id"]: [r.get(k) for k in keys] for r in found}

            both = [seen(ct.records(cfg, [ripe, sour])[0]) for cfg in (old, new)]
            need(both[0] == both[1], "get")
            need(refusal("NOT_FOUND", ct.records, new, [ripe + "-none"]), "a missing note")
            for op in ("search", "find"):
                asked = {"query": "fig", "limit": 5}
                one, two = (ct.invoke(cfg, op, asked)[0] for cfg in (old, new))
                need(
                    [seen(one["hits"]), one["truncated"]] == [seen(two["hits"]), two["truncated"]],
                    op,
                )
            one, two = (ct.recall(cfg, [("search", "fig")], 5)["records"] for cfg in (old, new))
            need(seen(one) == seen(two), "recall")
            asked = {"project": "one", "kinds": ["fact"]}
            started = ct.invoke(new, "start", asked)[0]["records"]
            need(seen(started) == both[0], "start")
            past = ct.invoke(new, "history", {"record_id": ripe})[0]["versions"]
            need([v["state"] for v in past] == ["current"], "history")
        except NO_GAIN:
            return False
    return True


def fields(repo):
    """Whether it keeps kind and project beside the text, and gives back all Savia2 reads of them.
    A gain, never a condition: without it, both go in the text as before.
    """
    with components.sandbox() as tmp:
        cfg = ct.synthetic(tmp, repo)
        (tmp / "scope.json").write_bytes(encode({"principal": "rehearsal", "namespace": "test"}))
        try:
            ct.invoke(cfg, "init", {})
            sent = batch(["The fig is ripe.", "The fig is sour."])
            sent["observe"][0].update(kind="fact", project="one")
            rows = ct.invoke(cfg, "batch", sent)[0]["observe"]
            ripe, sour = (r["record_id"] for r in rows)
            own, none = ct.records(cfg, [ripe, sour])[0]
            need((own.get("kind"), own.get("project")) == ("fact", "one"), "fields are lost")
            need(not {"kind", "project"} & set(none), "fields out of nowhere")
            asked = {"queries": [], "limit": 1, "cut": 5, "all": True}
            every = ct.invoke(cfg, "recall", asked)[0]["records"]
            seen = {r["record_id"]: (r.get("project"), r["length"]) for r in every}
            need(seen == {ripe: ("one", 16), sour: (None, 16)}, "not every note is listed")
            for op in ("search", "find"):
                asked = {"queries": [[op, "fig", {"project": "one"}]], "limit": 5}
                hits = ct.invoke(cfg, "recall", asked)[0]["records"]
                need([r["record_id"] for r in hits] == [ripe], "a project cannot be asked for")
            # A withdrawn text stays withdrawn whatever it is now said to belong to.
            ct.invoke(cfg, "batch", batch([], [(ripe, 1)]))
            # And it can be asked about, to know it also under the labels it once had.
            asked = {"queries": [], "limit": 1}
            asked["withdrawn"] = ["The fig is ripe.", "The fig is sour."]
            held = ct.invoke(cfg, "recall", asked)[0]["withdrawn"]
            need(held == [True, False], "what was withdrawn cannot be asked for")
            back = batch(["The fig is ripe."])
            back["observe"][0].update(kind="lesson", project="two", idempotency_key="again")
            need(
                refusal("WITHDRAWN_BEFORE", ct.invoke, cfg, "batch", back),
                "a withdrawn text comes back under another project",
            )
            copying(cfg, ct.invoke(cfg, "export", {})[0])
        except NO_GAIN:
            return False
    return True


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
