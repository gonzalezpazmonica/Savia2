"""Cortex is read through its public door: `cortex read`, or the tools of its MCP server.

The built-in Cortex has neither. Point SAVIA2_TEST_CORTEX at a copy of one with `cortex read` and
its `start` step to run the rest.
"""

import contextlib
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from test_fields import EDITION, Projected
from test_memory import needs_node
from test_savia import Fresh

from s2 import components, contracts, recall, setup, start
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Stop

PUBLIC = bool(EDITION) and (Path(EDITION) / "src/start.ts").is_file()
needs_public = unittest.skipUnless(PUBLIC, "SAVIA2_TEST_CORTEX is not a Cortex with `cortex read`")


def row(ident="a", **more):
    base = {"record_id": ident, "version": 1, "source_ref": "test", "withdrawn_at": None}
    return {**base, "observed_at": "2026-01-05T10:00:00.000Z", "text": "The fig is ripe.", **more}


class Server:
    """An MCP server that answers each tool with the version and the warnings it is given."""

    def __init__(self, answers, version="1", warnings=()):
        self.answers, self.version, self.warnings = answers, version, list(warnings)
        self.called = []

    @contextlib.contextmanager
    def __call__(self, _cfg):
        yield self

    def tools(self):
        return [{"name": name} for name in self.answers]

    def call(self, name, arguments):
        self.called.append(name)
        data = self.answers[name]
        answer = {"schema_version": self.version, "status": "ok", "data": data}
        return True, {**answer, "warnings": self.warnings}


CFG = {"kind": "own", "mcp": True, "read_only": False}
ANSWERS = {
    "cortex_get": row(kind=None, project=None, entered_via="form", principal="p"),
    "cortex_search": {"hits": [row()], "truncated": False},
    "cortex_find": {"hits": [row()], "truncated": False},
}
CALLS = (("get", [{"record_id": "a"}]), ("search", {"query": "fig", "limit": 1}))


class ThroughMcp(unittest.TestCase):
    def ask(self, server, op, args):
        with patch("s2.transport.server", server):
            return ct.invoke(CFG, op, args)

    def test_every_version_that_is_known_is_read(self):
        for version in ("1", "2", "3"):
            with self.subTest(version=version):
                data, _ = self.ask(Server(ANSWERS, version), *CALLS[0])
                self.assertEqual(data[0]["text"], "The fig is ripe.")
                self.assertNotIn("project", {k for k, v in data[0].items() if v is None})
                self.assertEqual(
                    self.ask(Server(ANSWERS, version), *CALLS[1])[0]["truncated"], False
                )

    def test_an_unknown_version_is_refused_and_says_so(self):
        for op, args in (*CALLS, ("find", {"query": "fig", "limit": 1})):
            for version in ("4", "x" * 500, 2):
                with self.subTest(op=op, version=version), self.assertRaises(Stop) as caught:
                    self.ask(Server(ANSWERS, version), op, args)
                said = str(caught.exception)
                self.assertIn(f"cortex_{op}", said)
                self.assertIn("does not know", said)
                self.assertLess(len(said), 300)

    def test_the_warnings_reach_the_caller(self):
        warned = [{"code": "WITHDRAWN_BY_LEDGER", "count": 2}]
        warned += [{"code": "WITHDRAWAL_LEDGER_DAMAGED", "count": 1}]
        for op, args in (*CALLS, ("recall", {"queries": [["search", "fig"]], "limit": 1})):
            with self.subTest(op=op):
                _, told = self.ask(Server(ANSWERS, "3", warned), op, args)
                self.assertEqual(told, ["WITHDRAWN_BY_LEDGER", "WITHDRAWAL_LEDGER_DAMAGED"])

    def test_the_warnings_reach_the_person_in_words(self):
        warned = [{"code": "WITHDRAWN_BY_LEDGER", "count": 2}]
        warned += [{"code": "WITHDRAWAL_LEDGER_DAMAGED", "count": 1}]
        with (
            patch("s2.transport.configuration", return_value=CFG),
            patch("s2.transport.is_new", return_value=False),
            patch("s2.transport.server", Server(ANSWERS, "3", warned)),
        ):
            said = recall.recall("fig")["warning"]
        self.assertIn("older than its withdrawal ledger", said)
        self.assertIn("ledger is damaged", said)
        self.assertNotIn("fig", said)


class History(unittest.TestCase):
    VERSIONS = {
        "versions": [
            {"record_id": "a", "validity": "ya no vale", "text": "The fig was green."},
            {"record_id": "b", "validity": "vigente", "text": "The fig is ripe."},
        ],
        "truncated": False,
    }

    def view(self, server, **kw):
        with (
            patch("s2.transport.configuration", return_value=CFG),
            patch("s2.transport.server", server),
        ):
            return mem.view("b", **kw)

    def test_it_comes_when_it_is_asked_for(self):
        server = Server({**ANSWERS, "cortex_history": self.VERSIONS}, "2")
        with patch.dict(server.answers, {"cortex_get": row("b")}):
            out = self.view(server, history=True)
        self.assertEqual([v["state"] for v in out["versions"]], ["replaced", "current"])
        self.assertEqual(out["versions"][0]["untrusted_text"], "The fig was green.")

    def test_it_never_comes_on_its_own(self):
        server = Server({"cortex_get": row("b"), "cortex_history": self.VERSIONS}, "2")
        out = self.view(server)
        self.assertNotIn("versions", out)
        self.assertNotIn("green", json.dumps(out))
        self.assertEqual(server.called, ["cortex_get"])

    def test_a_cortex_without_history_says_so(self):
        with self.assertRaisesRegex(Stop, "history"):
            self.view(Server({"cortex_get": row("b")}), history=True)


@needs_node
class BuiltIn(Fresh):
    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")

    def test_it_is_read_by_the_adapter(self):
        self.assertFalse(contracts.cortex(ct.ENGINE).get("read"))

    def test_it_has_no_history(self):
        from test_savia import saved

        ident = saved([{"text": "The fig is ripe.", "source": "t"}])["observe"][0]["record_id"]
        with self.assertRaisesRegex(Stop, "history"):
            mem.view(ident, history=True)


@needs_node
@needs_public
class Public(Projected):
    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")
        components.use("cortex", repo=EDITION)

    def fill(self):
        notes = [
            {"text": "The parsley is green.", "kind": "fact", "project": "kitchen"},
            {"text": "The kettle is red.", "kind": "decision"},
            {"text": "[shared] [lesson] The pan is hot."},
            {"text": "The hose is long.", "project": "garden"},
            {"text": "Nothing but parsley here."},
        ]
        return self.outside(*notes)

    def by_adapter(self):
        """The same memory, read as with a Cortex that has no `cortex read`."""
        entry = {**components.state()["in_use"]["cortex"], "read": False}
        return patch("s2.components.ready", return_value=entry), patch(
            "s2.components.state", return_value={"in_use": {"cortex": entry}}
        )

    def answers(self, ids):
        return {
            "view": [mem.view(i) for i in ids],
            "search": mem.search("parsley"),
            "find": mem.search("parsley", rank=True),
            "recall": mem.recall("parsley"),
            "start": mem.recall(),
            "class": mem.recall("[fact]"),
        }

    def spied(self, work):
        """What was run to do it."""
        ran, run = [], ct.subprocess.run

        def spy(cmd, **kw):
            ran.append((cmd, kw.get("input")))
            return run(cmd, **kw)

        with patch("s2.transport.subprocess.run", spy):
            work()
        return ran

    def test_the_rehearsal_finds_it(self):
        self.assertIs(components.state()["in_use"]["cortex"]["read"], True)

    def test_every_reading_goes_through_it(self):
        ids = self.fill()
        with self.project("kitchen"):
            ran = self.spied(lambda: self.answers(ids[:2]))
        self.assertTrue(ran)
        for cmd, _ in ran:
            self.assertNotIn(str(ct.LOCAL), cmd)
            self.assertTrue({"read", "status"} & set(cmd), cmd)

    def test_both_ways_give_the_same(self):
        ids = self.fill()
        mem_cfg = ct.configuration()
        ct.invoke(mem_cfg, "batch", contracts.batch([], [(ids[4], 1)]))
        with self.project("garden"), self.project("kitchen"):
            public = self.answers(ids)
            one, two = self.by_adapter()
            with one, two:
                self.assertFalse(ct.configuration().get("read"))
                self.assertEqual(self.answers(ids), public)

    def test_a_missing_note_is_told_the_same(self):
        self.fill()
        with self.assertRaisesRegex(Stop, "NOT_FOUND"):
            mem.view("none")

    def test_the_start_counts_every_note_of_a_class(self):
        self.outside(*({"text": f"Rule number {i}.", "kind": "decision"} for i in range(60)))
        with self.project("kitchen"):
            memory = {}
            ran = self.spied(lambda: memory.update(start.start()["memory"]))
        self.assertEqual(memory["counts"]["decision"]["total"], 60)
        self.assertNotIn("at least", json.dumps(memory))
        self.assertNotIn("older_notes", memory)
        self.assertTrue(any(b'"start"' in (body or b"") for _, body in ran))

    def test_backups_are_asked_about_only_when_they_can_be_near_their_limit(self):
        self.fill()
        ran = self.spied(mem.recall)
        self.assertFalse([cmd for cmd, _ in ran if "status" in cmd])
        with patch("s2.transport.SMALL", 0):
            ran = self.spied(mem.recall)
        self.assertTrue([cmd for cmd, _ in ran if "status" in cmd])

    def test_more_than_a_page_of_sources_is_completed(self):
        for first in (0, 260):
            numbers = range(first, first + 260)
            self.outside(*({"text": f"Rule number {i}.", "kind": "decision"} for i in numbers))
        notes = mem.recall()["notes"]
        self.assertIn("Rule number 519.", [n["text"] for n in notes])
        self.assertEqual({n["source"] for n in notes}, {"other"})

    def correct(self, ident, new):
        """As Cortex corrects a note once the person said yes: the old text stays as history."""
        cfg = ct.configuration()
        payload = {
            "operation": "correct",
            "record_id": ident,
            "expected_version": 1,
            "change_reason": "It changed.",
            "text": new,
            "provenance": {"source_ref": "other", "observed_at": "2026-01-06T10:00:00.000Z"},
        }
        script = (
            "const [src, scope, db, payload] = process.argv.slice(1);"
            "const {loadIdentity} = await import(src + '/identity.ts');"
            "const {Store} = await import(src + '/store.ts');"
            "const store = new Store(db);"
            "const done = store.acceptProposal(loadIdentity(scope).scope, 'p1',"
            " JSON.parse(payload), () => {});"
            "console.log(done.record_id); store.close()"
        )
        code = ["--input-type=module", "-e", script]
        args = [str(Path(EDITION) / "src"), *ct.paths(cfg), json.dumps(payload)]
        done = subprocess.run(
            [*ct.node(), *code, *args],
            capture_output=True,
            text=True,
            env=ct.environment(cfg),
            timeout=30,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-400:])
        return done.stdout.strip()

    def test_history_comes_only_when_asked(self):
        ident = self.correct(self.fill()[0], "The parsley is dry.")
        self.assertNotIn("green", json.dumps([mem.view(ident), mem.recall()]))
        out = mem.view(ident, history=True)
        self.assertEqual([v["state"] for v in out["versions"]], ["replaced", "current"])
        self.assertEqual(out["versions"][0]["untrusted_text"], "The parsley is green.")

    def test_history_of_a_note_that_was_never_corrected(self):
        ident = self.fill()[0]
        out = mem.view(ident, history=True)
        self.assertEqual([v["state"] for v in out["versions"]], ["current"])

    def test_the_warnings_of_an_older_database_reach_the_start(self):
        ids = self.fill()
        db = Path(ct.paths(ct.configuration())[1])
        old = self.root / "old.sqlite"
        shutil.copy(db, old)
        ct.invoke(ct.configuration(), "batch", contracts.batch([], [(ids[1], 1)]))
        shutil.copy(old, db)
        said = mem.recall()
        self.assertIn("older than its withdrawal ledger", said["warning"])
        self.assertNotIn("kettle", json.dumps(said))

    def test_an_edition_whose_reading_differs_is_read_by_the_adapter(self):
        real = ct.invoke

        def other(cfg, op, args):
            data, warnings = real(cfg, op, args)
            if cfg.get("read") and op == "search":
                data = {**data, "hits": data["hits"][1:]}
            return data, warnings

        copy = self.root / "edition"
        shutil.copytree(EDITION, copy, ignore=shutil.ignore_patterns(".git", "node_modules"))
        with patch("s2.transport.invoke", other):
            self.assertIs(contracts.cortex(copy)["read"], False)
