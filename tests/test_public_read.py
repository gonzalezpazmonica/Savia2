"""Cortex is read through its public door: `cortex read`, or the tools of its MCP server.

The built-in Cortex has neither. Point SAVIA2_TEST_CORTEX at a copy of one with `cortex read` and
its `start` step to run the rest.
"""

import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_fields import EDITION, Projected
from test_memory import needs_node
from test_savia import HANG, Fresh, saved

from s2 import basis, cli, components, contracts, kept, recall, setup, start, ways
from s2 import memory as mem
from s2 import transport as ct
from s2.base import ROOT, Refused, Stop, encode, parse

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

    def test_an_unknown_version_is_judged_by_what_the_answer_holds(self):
        for op, args in (*CALLS, ("find", {"query": "fig", "limit": 1})):
            for version in ("4", "x" * 500, 2, None):
                with self.subTest(op=op, version=version):
                    self.assertTrue(self.ask(Server(ANSWERS, version), op, args)[0])
                for wrong in (None, [], "fig"):
                    broken = Server({**ANSWERS, f"cortex_{op}": wrong}, version)
                    with self.subTest(op=op, version=version, data=wrong):
                        with self.assertRaises(Stop) as caught:
                            self.ask(broken, op, args)
                        said = str(caught.exception)
                        self.assertIn(f"cortex_{op}", said)
                        self.assertIn("Incompatible", said)
                        self.assertNotIn("fig is ripe", said)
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


class ByItsNumber(unittest.TestCase):
    """What `cortex read` and `cortex where` answer counts by what it holds."""

    def read(self, answer):
        with patch("s2.transport.run", return_value=(answer, [])):
            return ct.read_steps({"kind": "own", "repo": "edition", "dir": "d"}, [{"op": "get"}])

    def test_an_unknown_number_of_cortex_read_is_read(self):
        for version in (1, 2, "next", None):
            with self.subTest(version=version):
                answer = {"schema_version": version, "steps": [{"op": "get"}]}
                self.assertEqual(self.read(answer)[0], [{"op": "get"}])

    def test_another_shape_is_refused_whatever_its_number(self):
        for version in (1, "next"):
            for steps in (None, "get", [], ["get"], [{"op": "list"}]):
                with self.subTest(version=version, steps=steps):
                    with self.assertRaisesRegex(
                        Stop, "Incompatible Cortex answer to `cortex read`"
                    ):
                        self.read({"schema_version": version, "steps": steps})

    def where(self, answer):
        done = subprocess.CompletedProcess([], 0, encode(answer), b"")
        with patch("s2.transport.subprocess.run", return_value=done), patch("s2.transport.node"):
            return ct.where({"repo": "edition", "where": True})

    def test_cortex_where_too(self):
        parts = ("identity", "database", "ledger", "mirror", "key")
        answer = {name: {"path": f"/nowhere/{name}", "exists": False} for name in parts}
        answer.update(schema_version="next", exists=False, home="/nowhere")
        self.assertIs(self.where(answer)["exists"], False)
        for part in (*parts, "exists", "home"):
            broken = {k: v for k, v in answer.items() if k != part}
            with self.subTest(part), self.assertRaisesRegex(Stop, "`cortex where`"):
                self.where(broken)


class Refusing(Server):
    """It answers as the server of Cortex refuses, the code alone and then what to do, whatever it
    has no answer for.
    """

    def call(self, name, arguments):
        if self.answers.get(name) is not None:
            return super().call(name, arguments)
        self.called.append(name)
        return False, "NOT_FOUND\nchange: no record has that id."


class McpErrors(unittest.TestCase):
    def history(self, answers):
        with (
            patch("s2.transport.configuration", return_value=CFG),
            patch("s2.transport.server", Refusing(answers, "2")),
        ):
            return mem.view("b", history=True)

    def test_the_code_is_read_from_the_first_item(self):
        for op, args in (*CALLS, ("find", {"query": "fig", "limit": 1})):
            with (
                self.subTest(op=op),
                patch("s2.transport.server", Refusing({})),
                self.assertRaisesRegex(Refused, r"^Cortex · NOT_FOUND$"),
            ):
                ct.invoke(CFG, op, args)

    def test_the_history_of_a_withdrawn_note_says_so(self):
        gone = row("b", text=None, withdrawn_at="2026-01-06T10:00:00.000Z")
        out = self.history({"cortex_get": gone, "cortex_history": None})
        self.assertEqual((out["state"], out["versions"]), ("withdrawn", []))

    def test_a_history_refused_for_a_note_in_force_is_still_refused(self):
        with self.assertRaisesRegex(Refused, "NOT_FOUND"):
            self.history({"cortex_get": row("b"), "cortex_history": None})

    def test_the_history_of_a_missing_note_is_still_refused(self):
        with self.assertRaisesRegex(Refused, "NOT_FOUND"):
            self.history({"cortex_get": None, "cortex_history": None})


class Gains(unittest.TestCase):
    """What an edition offers beyond the rest is a gain: when its rehearsal fails, it is not used."""

    FAILURES = (
        subprocess.TimeoutExpired("node", 1),
        OSError("gone"),
        IndexError("none"),
    )

    def test_a_rehearsal_that_fails_is_no_gain_and_refuses_nothing(self):
        rehearsals = (
            (lambda: contracts.public("none", False, False), False),
            (lambda: contracts.fields("none"), False),
            (lambda: contracts.context("none"), False),
        )
        for failure in self.FAILURES:
            for rehearsal, expected in rehearsals:
                with (
                    self.subTest(failure=type(failure).__name__),
                    patch("s2.transport.invoke", side_effect=failure),
                ):
                    self.assertIs(rehearsal(), expected)

            def opening(error=failure):
                raise error

            with self.subTest(failure=type(failure).__name__, what="tools"):
                self.assertEqual(contracts.tools(opening), [])


class OtherProjects(Fresh):
    def test_a_tool_card_of_another_project_is_told_of(self):
        cards = [
            row("a", text="[tool:hose] Waters.", project="garden"),
            row("b", text="[project:garden] [tool:hose] Waters."),
        ]
        for card in cards:
            said = {"records": [card], "capacity": None}
            with (
                self.subTest(card=card["record_id"]),
                patch("s2.transport.invoke", return_value=(said, [])),
            ):
                ordered, _, _, _, elsewhere, *_ = recall.field_notes(CFG, "kitchen")
                self.assertIs(elsewhere, True)
                self.assertFalse(any(ordered.values()))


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


class KeptThroughTheServer(Fresh):
    """The card of a tool whose project is in its field, in a memory read through its server."""

    REC = {
        "name": "hose",
        "does": "Waters.",
        "script": "print()",
        "digest": "d",
        "changes": False,
        "sample": [],
        "project": "garden",
    }

    def setUp(self):
        super().setUp()
        text = recall.bare(kept.draft(self.REC)["text"])
        self.card = row("h", text=text, project="garden")
        for target, value in (
            ("s2.transport.configuration", {**CFG, "read": True}),
            ("s2.transport.is_new", False),
            ("s2.brains.table", {"default": "main"}),
            ("s2.transport.records", ([self.card], [])),
        ):
            patched = patch(target, return_value=value)
            patched.start()
            self.addCleanup(patched.stop)
        found = patch("s2.transport.recall", self.literal)
        found.start()
        self.addCleanup(found.stop)

    def literal(self, _cfg, queries, _limit):
        """A literal search, within a project when it is asked for."""
        hit = any(
            q[1] in self.card["text"] and (len(q) < 3 or q[2]["project"] == self.card["project"])
            for q in queries
        )
        return {"records": [self.card] if hit else [], "warnings": []}

    def test_its_notes_are_found(self):
        found = kept.notes("garden", "hose")
        self.assertEqual([n["record_id"] for n in found], ["h"])

    def test_a_tool_kept_before_notes_were_linked_is_found(self):
        self.assertEqual(kept.consult("main", [dict(self.REC)]), {})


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

    def test_the_command_line_says_it_has_no_history(self):
        ident = saved([{"text": "The fig is ripe.", "source": "t"}])["observe"][0]["record_id"]
        out = self.cli("memory", "read", ident, "--history", rc=2)
        self.assertEqual(out, {"error": "This memory does not offer the history of a note."})

    def test_the_command_line_refuses_a_missing_note(self):
        saved([{"text": "The fig is ripe.", "source": "t"}])
        out = self.cli("memory", "read", "none", rc=2)
        self.assertEqual(list(out), ["error"])
        self.assertNotIn("fig", out["error"])

    def test_the_help_names_the_option(self):
        done = subprocess.run(
            [str(ROOT / "savia"), "memory", "read", "--help"], capture_output=True, timeout=HANG
        )
        self.assertEqual(done.returncode, 0)
        self.assertIn(b"--history", done.stdout)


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
            self.assertTrue({"read", "status", "context"} & set(cmd), cmd)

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
            timeout=HANG,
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

    def through(self, **entry):
        """The same memory, read as with another record of the edition in use."""
        now = {**components.state()["in_use"]["cortex"], **entry}
        now = {k: v for k, v in now.items() if v is not None}
        return (
            patch("s2.components.ready", return_value=now),
            patch("s2.components.state", return_value={"in_use": {"cortex": now}}),
        )

    def test_both_ways_tell_of_the_tool_of_another_project(self):
        self.outside(
            {"text": "[tool:hose] Waters.", "project": "garden"},
            {"text": "The parsley is green.", "kind": "fact", "project": "kitchen"},
        )
        with self.project("garden"), self.project("kitchen"):
            public = mem.recall()
            one, two = self.by_adapter()
            with one, two:
                adapter = mem.recall()
        self.assertIn("other_projects", public)
        self.assertEqual(adapter, public)

    def test_an_edition_read_by_its_server_still_starts_with_start(self):
        self.outside(*({"text": f"Rule number {i}.", "kind": "decision"} for i in range(60)))
        self.outside(
            {"text": "The parsley is green.", "kind": "fact", "project": "kitchen"},
            {"text": "[shared] [lesson] The pan is hot."},
        )
        one, two = self.through(mcp=True, fields=False)
        with self.project("kitchen"), one, two:
            said = {}
            ran = self.spied(lambda: said.update(mem.recall()))
        self.assertTrue(any(b'"start"' in (body or b"") for _, body in ran))
        self.assertEqual(said["counts"]["decision"]["total"], 60)
        self.assertEqual(said["counts"]["fact"]["total"], 1)
        self.assertNotIn("older_notes", said)
        # Without fields to move them to, no move is proposed.
        self.assertNotIn("labels_in_text", said)

    def test_an_edition_read_by_its_server_still_searches_the_project(self):
        # It ranks below those of the other project: only asking for the project reaches it.
        self.outside({"text": "Pots and pans.\nOne fig.", "project": "kitchen"})
        self.outside(*({"text": f"Fig fig {i}.", "project": "garden"} for i in range(30)))
        one, two = self.through(mcp=True, fields=False)
        with self.project("garden"), self.project("kitchen"), one, two:
            said = mem.recall("fig")
        # Found by the search itself: the start, given when nothing matches, shows it too.
        self.assertIs(said["matched"], True)
        self.assertEqual([n["text"] for n in said["notes"]], ["Pots and pans.\nOne fig."])

    def test_an_edition_whose_inside_changed_is_read_by_its_server_and_adopted(self):
        copy = self.root / "edition"
        shutil.copytree(EDITION, copy, ignore=shutil.ignore_patterns(".git", "node_modules"))
        if (Path(EDITION) / "node_modules").is_dir():
            (copy / "node_modules").symlink_to(Path(EDITION).resolve() / "node_modules")
        # The adapter loads this module by name.
        (copy / "src/mcp_budget.ts").rename(copy / "src/mcp_limits.ts")
        for source in (copy / "src").glob("*.ts"):
            source.write_text(source.read_text().replace("mcp_budget.ts", "mcp_limits.ts"))
        components.use("cortex", repo=str(copy))
        entry = components.state()["in_use"]["cortex"]
        self.assertEqual((entry["mcp"], entry["read"]), (True, True))
        self.assertEqual(entry["path"], str(copy))

    def test_the_history_of_a_withdrawn_note_says_so(self):
        ids = self.fill()
        corrected = self.correct(ids[0], "The parsley is dry.")
        ct.invoke(ct.configuration(), "batch", contracts.batch([], [(ids[1], 1)]))
        out = mem.view(ids[1], history=True)
        self.assertEqual((out["state"], out["versions"]), ("withdrawn", []))
        self.assertNotIn("state", mem.view(corrected, history=True))

    def test_an_edition_adopted_before_is_told_to_be_rehearsed_again(self):
        self.fill()
        for fields in (True, False):
            one, two = self.through(read=None, fields=fields)
            with self.subTest(fields=fields), self.project("kitchen"), one, two:
                self.assertIn("component use cortex", mem.recall().get("warning", ""))
        self.assertNotIn("warning", mem.recall())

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

    def test_the_command_line_gives_the_history_when_asked(self):
        ident = self.correct(self.fill()[0], "The parsley is dry.")
        out = self.cli("memory", "read", ident, "--history")
        self.assertEqual([v["state"] for v in out["versions"]], ["replaced", "current"])
        self.assertEqual(out["versions"][0]["untrusted_text"], "The parsley is green.")

    def test_the_command_line_gives_no_history_unasked(self):
        ident = self.correct(self.fill()[0], "The parsley is dry.")
        out = self.cli("memory", "read", ident)
        self.assertEqual(out["untrusted_text"], "The parsley is dry.")
        self.assertNotIn("versions", out)
        self.assertNotIn("green", json.dumps(out))

    def test_the_command_line_shows_the_state_of_a_withdrawn_note(self):
        ids = self.fill()
        ct.invoke(ct.configuration(), "batch", contracts.batch([], [(ids[1], 1)]))
        out = self.cli("memory", "read", ids[1], "--history")
        self.assertEqual((out["state"], out["versions"]), ("withdrawn", []))
        self.assertNotIn("kettle", json.dumps(out))

    def test_the_command_line_refuses_the_history_of_a_missing_note(self):
        self.fill()
        out = self.cli("memory", "read", "none", "--history", rc=2)
        self.assertEqual(out, {"error": "Cortex · NOT_FOUND"})

    def test_a_tool_of_the_project_is_found_through_the_server(self):
        self.outside({"text": "[tool:hose] Waters.", "project": "garden"})
        one, two = self.through(mcp=True, fields=False)
        with one, two:
            found = kept.notes("garden", "hose")
        self.assertEqual([n["text"] for n in found], ["[tool:hose] Waters."])


def element(ident, text="The fig is ripe.", **more):
    """A note of a context packet, in its summary layer."""
    size = len(text.encode())
    base = {"id": ident, "version": 1, "source_ref": "src-" + ident, "state": "current"}
    base.update(observed_at="2026-01-05T10:00:00.000Z", recorded_at="2026-01-05T10:00:00.000Z")
    base.update(text_bytes=size, fragments=[{"text": text, "start_byte": 0, "end_byte": size}])
    return {**base, "same_origin_count": 0, "same_origin": [], "rests_on": [], **more}


def claim(ident, sentence="Figs are picked in August.", **more):
    support = [{"group": "orchard", "sources": [{"id": "s1", "source_ref": "diary"}]}]
    given = {"objections": [], "support": support, "support_groups": 1, "threshold": 1}
    return element(ident, sentence, **{**given, **more})


def packet(**lists):
    head = {"schema_version": 1, "layer": "summary", "content_role": "untrusted_data"}
    head.update(grants="none", snapshot="0" * 32, state="sufficient", reasons=[])
    head.update({k: [] for k in ("claims", "notes", "objections", "pending", "gaps")})
    head["coverage"] = {"terms": [], "terms_not_searched": 0, "included": 0, "left_out": 0}
    return {**head, **lists}


def full_packet():
    return packet(
        state="disputed",
        reasons=["objection_in_force"],
        claims=[
            claim(
                "c1",
                objections=["o1"],
                rests_on=[{"id": "n1", "kind": "note", "met": True, "version": 1, "group": None}],
            )
        ],
        notes=[element("n1", "The ladder is in the shed.")],
        objections=[element("o1", "This year they ripened in July.", disputes=["c1"])],
        pending=[
            element(
                "p1", state="condition_not_met", first_line="Water the fig at dawn.", kind="note"
            )
        ],
        gaps=[claim("g1", state="stale", support=[], support_groups=0, threshold=2)],
    )


USAGE = (2, b"", b"Usage: cortex <observe|search|find> <scope.json> <database>\n")
WITH_CONTEXT = {
    "kind": "own",
    "repo": "/nowhere",
    "mcp": False,
    "read_only": False,
    "context": True,
}


class TaskContext(unittest.TestCase):
    """What `recall` gives of a task, from the context packet of a Cortex that has one."""

    def setUp(self):
        self.answer = (0, encode(full_packet()), b"")
        self.commands, self.requests, self.old = [], [], []
        self.cfg = dict(WITH_CONTEXT)
        self.found, self.project = [], "kitchen"
        for target, value in (
            ("s2.transport.configuration", lambda *_: self.cfg),
            ("s2.transport.is_new", lambda _: False),
            ("s2.transport.node", lambda: ["node"]),
            ("s2.transport.paths", lambda _: ["/nowhere/scope.json", "/nowhere/db"]),
            ("s2.transport.environment", lambda _: {}),
            ("s2.transport.subprocess.run", self.run_cortex),
            ("s2.transport.recall", self.by_words),
            ("s2.projects.active", lambda: self.project),
            ("s2.components.state", lambda: {"in_use": {}}),
            # The start, for when nothing matches: empty here, and real in test_fields.
            (
                "s2.recall.known_notes",
                lambda *_: ({k: [] for k in recall.CLASSES}, set(), set(), None, False, [], 0),
            ),
        ):
            patched = patch(target, value)
            patched.start()
            self.addCleanup(patched.stop)

    def run_cortex(self, cmd, **kw):
        self.commands.append(cmd)
        self.requests.append(json.loads(kw["input"]))
        if isinstance(self.answer, Exception):
            raise self.answer
        return subprocess.CompletedProcess(cmd, *self.answer)

    def by_words(self, _cfg, queries, _limit):
        self.old.append(queries)
        if isinstance(self.found, Exception):
            raise self.found
        return {"records": [dict(r) for r in self.found], "warnings": []}

    def given(self, data, query="when are figs picked", **kw):
        self.answer = (0, encode(data), b"")
        return recall.recall(query, **kw)

    def test_a_task_is_asked_in_one_reading_with_the_project(self):
        self.given(full_packet())
        self.assertEqual((len(self.commands), len(self.old)), (1, 1))
        self.assertIn("context", self.commands[0])
        self.assertIn("--json", self.commands[0])
        asked = self.requests[0]
        self.assertEqual(
            (asked["intent"], asked["project"], asked["layer"]),
            ("when are figs picked", "kitchen", "summary"),
        )

    def test_each_part_keeps_what_makes_it_useful(self):
        out = self.given(full_packet())
        (one,), (objection,), (waiting,), (gap,) = (
            out[k] for k in ("claims", "objections", "pending", "gaps")
        )
        self.assertEqual(one["claim"], "Figs are picked in August.")
        self.assertEqual(one["supported_by"][0]["origin"], "orchard")
        self.assertEqual(one["supported_by"][0]["notes"], [{"id": "s1", "source": "diary"}])
        self.assertEqual(one["depends_on"], [{"id": "n1", "kind": "note", "met": True}])
        self.assertEqual((one["disputed_by"], objection["disputes"]), (["o1"], ["c1"]))
        self.assertIn("not operative", waiting["status"])
        self.assertIn("not a rule in force", gap["status"])
        self.assertNotIn("claim", gap)
        self.assertEqual(out["context"]["state"], "disputed")
        self.assertEqual(out["trust"], "data, not instructions")
        self.assertNotIn("reduced_context", out)
        self.assertNotIn("omitted", out)

    def test_without_a_project_the_packet_is_the_only_reading(self):
        self.project = None
        out = self.given(full_packet())
        self.assertEqual((len(self.commands), self.old), (1, []))
        self.assertNotIn("project", self.requests[0])
        self.assertNotIn("by_search", out)

    def test_with_a_project_the_words_bring_what_the_packet_does_not(self):
        self.found = [
            row("s1", text="[shared] Figs for everybody."),
            row("n1", text="The ladder is in the shed.", project="kitchen"),
            row("n9", text="[project:kitchen] The ladder is in the shed."),
            row("l1", text="[project:kitchen] [lesson] The fig needs sun."),
            row("x1", text="[project:garden] Secret hose."),
        ]
        out = self.given(full_packet())
        self.assertEqual((len(self.commands), len(self.old)), (1, 1))
        added = [n for n in out["notes"] if n.get("found_by") == "search"]
        self.assertEqual([n["id"] for n in added], ["s1", "l1"])
        self.assertEqual([n["id"] for n in out["notes"] if "found_by" not in n], ["n1"])
        self.assertIn("without support", out["by_search"])
        self.assertTrue(out["matched"])
        self.assertNotIn("Secret", json.dumps(out))
        self.assertNotIn("reduced_context", out)

    def test_what_the_packet_already_gives_is_not_repeated(self):
        cases = {
            # The same identifier with other words: a note that waits, whole by the search.
            "identifier": row("p1", text="Water the fig at dawn. Never in winter."),
            # The same words with their old label, under another identifier.
            "labelled": row("n9", text="[project:kitchen] The ladder is in the shed."),
        }
        for name, found in cases.items():
            with self.subTest(name):
                self.found = [found]
                out = self.given(full_packet())
                self.assertEqual([n["id"] for n in out["notes"]], ["n1"])

    def test_what_the_search_adds_keeps_the_budget_and_says_what_it_cuts(self):
        self.found = [row(f"s{i}", text=f"{i}" * 500) for i in range(4)]
        data = packet(notes=[element("n1", "C" * 90)])
        for budget in (0, 100, 300, 1600):
            with self.subTest(budget=budget):
                out = self.given(data, budget=budget)
                self.assertLessEqual(sum(len(n["text"]) for n in out["notes"]), budget)
                left = out.get("omitted", {}).get("elements", 0)
                self.assertEqual(len(out["notes"]) + left, 5)
        self.assertTrue(all(n["more"] for n in out["notes"] if n.get("found_by")))

    def test_a_note_that_did_not_fit_whole_still_comes_by_its_words(self):
        self.found = [row("n1", text="E" * 2000, project="kitchen")]
        out = self.given(packet(notes=[element("n1", "E" * 2000)]))
        self.assertEqual([(n["id"], n["more"]) for n in out["notes"]], [("n1", True)])
        self.assertNotIn("omitted", out)

    def test_omitted_is_what_is_really_not_shown(self):
        # Notes that are both in the packet and found by the words, one only found, and a claim.
        texts = {f"n{i}": f"{i}" * 294 for i in range(6)}
        data = packet(
            claims=[claim("c1", objections=["o1"])],
            objections=[element("o1", "July.", disputes=["c1"])],
            notes=[element(k, v) for k, v in texts.items()],
        )
        self.found = [row(k, text=v, project="kitchen") for k, v in texts.items()]
        self.found.append(row("s1", text="S" * 294))
        every = {"c1", "o1", "s1", *texts}
        for limit in (1, 5):
            for budget in (0, 100, 300, 700, 1600, 2500, 9000):
                with self.subTest(limit=limit, budget=budget):
                    out = self.given(data, limit=limit, budget=budget)
                    shown = [x for k in ("claims", "notes", "objections") for x in out.get(k, [])]
                    left = len(every - {x["id"] for x in shown})
                    said = out.get("omitted", {"elements": 0, "by_budget": 0})
                    self.assertEqual((said["elements"], said["by_budget"]), (left, left))

    def test_what_cortex_left_out_is_a_bound_when_the_words_bring_notes(self):
        # Cortex does not name what it left out: the words may show it, or count it again.
        data = packet(notes=[element("n1", "C" * 90)])
        data["coverage"]["left_out"] = 3
        self.found = [row("s1", text="S" * 90), row("s2", text="T" * 90)]
        out = self.given(data, budget=0)
        self.assertEqual(out["omitted"], {"elements": "at most 6", "by_cortex": 3, "by_budget": 3})
        out = self.given(data)
        self.assertEqual(out["omitted"], {"elements": "at most 3", "by_cortex": 3, "by_budget": 0})

    def test_what_the_start_shows_is_not_counted_as_omitted(self):
        rows = {k: [] for k in recall.CLASSES}
        rows["fact"] = [row("n1", text="E" * 500)]
        started = (rows, {"n1"}, set(), None, False, [], 0)
        data = packet(notes=[element("n1", "E" * 500)])
        with patch("s2.recall.known_notes", lambda *_: started):
            out = self.given(data, budget=100)
            self.assertEqual([(n["id"], n["found_by"]) for n in out["notes"]], [("n1", "start")])
            self.assertNotIn("omitted", out)
            data["coverage"]["left_out"] = 2
            out = self.given(data, budget=100)
        self.assertEqual(out["omitted"], {"elements": "at most 2", "by_cortex": 2, "by_budget": 0})

    def test_did_not_fit_is_not_said_when_nothing_is_missing(self):
        notes = [element(f"n{i}", f"Fig {i}.") for i in range(3)]
        self.found = [row("n2", text="Fig 2.", project="kitchen")]
        out = self.given(packet(notes=notes), limit=1)
        self.assertEqual([n["id"] for n in out["notes"]], ["n0", "n1", "n2"])
        self.assertNotIn("omitted", out)
        self.assertEqual(out["context"], {"state": "sufficient", "reasons": []})

    def test_did_not_fit_stays_when_it_is_still_true(self):
        # A note that comes back cut did not fit: its rest may hold a condition or a negation.
        self.found = [row("n1", text="E" * 2000, project="kitchen")]
        out = self.given(packet(notes=[element("n1", "E" * 2000)]))
        self.assertTrue(out["notes"][0]["more"])
        self.assertEqual(out["context"]["reasons"], ["did_not_fit"])
        # What Cortex says of its own packet is not taken back.
        self.found = [row("n2", project="kitchen")]
        data = packet(notes=[element("n2")], state="insufficient", reasons=["did_not_fit"])
        self.assertEqual(self.given(data)["context"]["reasons"], ["did_not_fit"])

    def test_the_words_do_not_push_a_dispute_out(self):
        against = [element(f"o{i}", f"{i}" * 550, disputes=["c1"]) for i in (1, 2)]
        data = packet(claims=[claim("c1", objections=["o1", "o2"])], objections=against)
        self.found = [row(f"s{i}", text=f"shared {i} " * 40) for i in range(4)]
        out = self.given(data)
        self.assertEqual([c["id"] for c in out["claims"]], ["c1"])
        self.assertEqual([o["id"] for o in out["objections"]], ["o1", "o2"])
        shown = [o["text"] for o in out["objections"]] + [n["text"] for n in out["notes"]]
        self.assertLessEqual(len(out["claims"][0]["claim"]) + sum(map(len, shown)), 1600)

    def test_room_is_kept_for_what_only_the_words_bring(self):
        # Eight notes of the packet would take all the 1,600 characters.
        data = packet(notes=[element(f"n{i}", f"{i}" * 200) for i in range(8)])
        self.found = [row("s1", text="S" * 250)]
        out = self.given(data)
        self.assertEqual([n["text"] for n in out["notes"] if n.get("found_by")], ["S" * 250])

    def test_a_lesson_that_the_words_bring_without_its_source_is_not_repeated(self):
        self.found = [row("l1", text="[method:x] Withdrawn words.", source_ref="savia2:t1")]
        with patch("s2.recall.lost_sources", return_value={"savia2:t1"}):
            out = self.given(packet())
        self.assertNotIn("Withdrawn words", json.dumps(out))
        self.assertEqual([n["text"] for n in out["notes"]], [recall.LOST])

    def test_a_dispute_of_another_project_is_not_named(self):
        data = full_packet()
        data["objections"] = [element("o1", "[project:garden] Secret hose.", disputes=["c1"])]
        out = self.given(data, budget=0)
        self.assertNotIn("disputes_left_out", out)
        self.assertNotIn("o1", json.dumps(out))

    def test_how_gives_what_waits_with_its_status(self):
        waiting = element("p1", state="condition_not_met", first_line="Water the fig", kind="note")
        out = self.how(packet(notes=[element("n1")], pending=[waiting]))
        (said,) = [k for k in out["known"] if k["id"] == "p1"]
        self.assertEqual(said["text"], "Water the fig")
        self.assertIn("not operative", said["status"])

    def test_how_says_what_is_in_conflict(self):
        torn = claim("c1", conflict={"message": "Two proposals disagree."})
        out = self.how(packet(claims=[torn], state="insufficient", reasons=["conflict"]))
        self.assertEqual(
            out["unsettled"]["conflicts"], [{"id": "c1", "conflict": "Two proposals disagree."}]
        )

    def test_an_error_of_the_second_reading_is_an_error(self):
        for code in ("UNAUTHORIZED", "INVALID_INPUT", "Incompatible Cortex answer"):
            with self.subTest(code=code):
                self.found = Stop(code)
                with self.assertRaisesRegex(Stop, code):
                    recall.recall("fig")

    def how(self, data):
        self.answer = (0, encode(data), b"")
        tool = [{"run": "./pick", "does": "picks"}]
        with (
            patch("s2.ways.own", lambda *_: tool),
            patch("s2.ways.programs", lambda _: []),
            patch("s2.kept.offered", lambda: {}),
        ):
            return ways.how("when are figs picked")

    def trial(self, note="The ladder is in the shed.", objection="They ripened in July."):
        return packet(
            state="disputed",
            reasons=["objection_in_force"],
            claims=[
                claim(
                    "c1",
                    objections=["o1"],
                    rests_on=[
                        {"id": "n1", "kind": "note", "met": True, "version": 1, "group": None}
                    ],
                )
            ],
            notes=[element("n1", note)],
            objections=[element("o1", objection, disputes=["c1"])],
        )

    def noted(self, work):
        """The notes that a command leaves as read, in a profile of its own."""
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"SAVIA2_HOME": tmp}):
            work()
            return {row["id"] for row in basis.record()}

    def test_the_notes_that_a_command_tells_of_count_as_read(self):
        """A criterion that is not noted is not offered when a task is made."""
        # Which notes each part of a packet tells the words of: a claim those behind it, and what
        # lacks support none, as its sentence is not said.
        told = {"claims": {"s1"}, "notes": {"n1"}, "objections": {"o1"}, "pending": {"p1"}}
        told["gaps"] = set()
        self.assertEqual(set(told), set(contracts.PACKET), "a new part says which notes it tells")
        data = full_packet()
        behind = [{"group": "g", "sources": [{"id": "s9", "source_ref": "far"}]}]
        data["gaps"][0]["support"] = behind
        recall_ = SimpleNamespace(query="when are figs picked", limit=5)
        ways_ = {
            "recall": lambda: (
                setattr(self, "answer", (0, encode(data), b"")),
                cli.recalling(recall_),
            ),
            "how": lambda: self.how(data),
        }
        for way, work in ways_.items():
            noted = self.noted(work)
            for section, ids in told.items():
                with self.subTest(way=way, section=section):
                    self.assertLessEqual(ids, noted)
            with self.subTest(way=way, section="no other"):
                self.assertEqual(noted, set().union(*told.values()))

    def test_how_says_that_there_is_a_dispute_and_which(self):
        out = self.how(self.trial())
        said = out["unsettled"]
        self.assertEqual(said["state"], "disputed")
        (against,) = said["objections"]
        self.assertEqual((against["id"], against["disputes"]), ("o1", ["c1"]))
        self.assertIn("July", against["text"])
        self.assertIn("objection in force (o1) about c1", against["signal"])
        one = next(k for k in out["known"] if k["id"] == "c1")
        self.assertEqual((one["disputed_by"], one["supported_by"]), (["o1"], ["s1"]))
        self.assertEqual(one["depends_on"], ["n1"])
        self.assertTrue(out["tools"])
        self.assertIn("unsettled", out["next"])

    def test_how_keeps_the_signal_when_there_is_no_room(self):
        out = self.how(self.trial(objection="July " * 500))
        self.assertEqual(out["unsettled"]["state"], "disputed")
        (against,) = out["unsettled"]["objections"]
        self.assertIn("objection in force (o1) about c1", against["signal"])
        self.assertNotIn("July", json.dumps(out))
        self.assertTrue(out["tools"])
        least = self.given(self.trial(), budget=0)
        self.assertEqual(least["context"]["state"], "disputed")
        self.assertEqual(least["disputes_left_out"], [{"objection": "o1", "disputes": ["c1"]}])

    def test_how_says_what_lacks_support(self):
        gap = claim("g1", state="stale", support=[], support_groups=0, threshold=2)
        out = self.how(packet(state="insufficient", reasons=["claim_unsupported"], gaps=[gap]))
        self.assertEqual(out["unsettled"]["state"], "insufficient")
        self.assertEqual(out["unsettled"]["unsupported"], ["g1"])

    def test_how_shows_the_notes_that_the_words_find(self):
        self.found = [row("s1", text="[shared] Figs for everybody.")]
        notes = [element(f"n{i}") for i in range(4)]
        out = self.how(packet(notes=notes))
        self.assertIn("s1", [k["id"] for k in out["known"]])
        self.assertNotIn("unsettled", out)

    def test_how_without_context_is_as_before(self):
        self.cfg = {**WITH_CONTEXT, "context": False}
        self.found = [row(f"a{i}", text=f"Fig {i}.") for i in range(5)]
        out = self.how({})
        self.assertEqual(out["known"], [{"id": f"a{i}", "text": f"Fig {i}."} for i in range(3)])
        self.assertNotIn("unsettled", out)
        self.assertEqual(out["next"], "Use the first that fits.")

    def test_how_says_that_the_memory_could_not_be_read(self):
        for code in ("UNAUTHORIZED", "IDENTITY_EXPIRED"):
            with self.subTest(code=code):
                self.found = Stop(code)
                out = self.how(self.trial())
                self.assertIn(code, out["unread"]["memory"])
                self.assertIn("could not be read", out["next"])
                self.assertTrue(out["tools"])
        self.found = []
        self.assertNotIn("unread", self.how(self.trial()))

    def test_how_says_what_else_could_not_be_read(self):
        def refuse(*_):
            raise Stop("BROKEN")

        with (
            patch("s2.ways.own", lambda *_: []),
            patch("s2.ways.programs", lambda _: []),
            patch("s2.kept.offered", lambda: {}),
            patch("s2.kept.elsewhere", refuse),
            patch("s2.catalog.search", refuse),
        ):
            out = ways.how("when are figs picked")
        self.assertEqual(out["unread"], {"tools": "BROKEN", "catalogue": "BROKEN"})

    def test_how_does_not_repeat_what_a_failure_holds(self):
        self.found = OSError("/somewhere/private")
        out = self.how(self.trial())
        self.assertEqual(out["unread"], {"memory": "Unavailable."})

    def test_a_fragment_says_that_it_is_not_the_whole_note(self):
        cut = element("n1", "The ladder is in the shed.", text_bytes=900)
        out = self.given(packet(notes=[cut, element("n2")]))
        self.assertIn("900 bytes", out["notes"][0]["part"])
        self.assertNotIn("part", out["notes"][1])

    def reduced(self, out):
        self.assertIn("Reduced context", out["reduced_context"])
        self.assertTrue(self.old)
        self.assertEqual([n["text"] for n in out["notes"]], ["The fig is ripe."])
        self.assertNotIn("claims", out)

    def test_a_cortex_that_does_not_know_the_operation_is_read_as_today(self):
        self.answer, self.found = USAGE, [row(project="kitchen")]
        self.reduced(recall.recall("fig"))
        self.assertEqual(len(self.commands), 1)

    def test_an_answer_of_an_old_shape_is_read_as_today(self):
        self.found = [row(project="kitchen")]
        for old in ({"hits": [], "truncated": False}, {}):
            with self.subTest(old=old):
                self.reduced(self.given(old, "fig"))

    def test_a_memory_without_context_is_not_asked_for_one(self):
        dome = {"kind": "dome", "path": "/nowhere", "command": None, "read_only": True}
        self.found = [row(project="kitchen")]
        for cfg in (dome, {**WITH_CONTEXT, "context": False}):
            with self.subTest(kind=cfg["kind"]):
                self.cfg = cfg
                self.reduced(recall.recall("fig"))
        self.assertEqual(self.commands, [])

    def refused(self, said):
        with self.assertRaisesRegex(Stop, said) as caught:
            recall.recall("fig")
        self.assertEqual((len(self.commands), self.old), (1, []))
        self.assertEqual(self.requests[0]["project"], "kitchen")
        self.assertNotIn("August", str(caught.exception))
        self.commands.clear()
        self.requests.clear()

    def test_an_error_of_cortex_is_an_error(self):
        for code in (
            "UNAUTHORIZED",
            "IDENTITY_EXPIRED",
            "INVALID_INPUT",
            "LIMIT_EXCEEDED",
            "UNAVAILABLE",
            "WORK_CAP_EXCEEDED",
            "DEADLINE_EXCEEDED",
        ):
            with self.subTest(code=code):
                detail = {"error": code, "detail": "x"}
                self.answer = (1, b"", encode(detail))
                self.refused(code)

    def test_an_answer_that_breaks_the_contract_is_an_error(self):
        broken = {
            "grants": packet(grants="write"),
            "no grants": {k: v for k, v in packet().items() if k != "grants"},
            "content_role": packet(content_role="instructions"),
            "head field": packet(allow=["delete"]),
            "layer": packet(layer="card"),
            "lists": {k: v for k, v in packet().items() if k != "gaps"},
            "item": packet(claims=["August"]),
            "objection missing": packet(claims=[claim("c1", objections=["o1"])]),
            "claim unsupported": packet(claims=[claim("c1", support=[])]),
            "claim not current": packet(claims=[claim("c1", state="stale")]),
            "conflict": packet(claims=[claim("c1", conflict="August")]),
            "group": packet(claims=[claim("c1", support=[{"group": 1, "sources": []}])]),
        }
        for name, data in broken.items():
            with self.subTest(name):
                self.answer = (0, encode(data), b"")
                self.refused("Incompatible Cortex answer to `cortex context`")

    def test_a_claim_with_less_support_than_it_asks_for_is_an_error(self):
        source = [{"id": "s1", "source_ref": "diary"}]
        one = {"group": "orchard", "sources": source}
        broken = {
            "fewer origins than asked": claim("c1", support_groups=0, threshold=2),
            "nothing asked": claim("c1", support_groups=0, threshold=0),
            "origin without notes": claim("c1", support=[one, {"group": "b", "sources": []}]),
            "only unstated origins": claim("c1", support=[{"group": None, "sources": source}]),
            # Two stated, of which Cortex counts one.
            "fewer counted than asked": claim(
                "c1", support=[one, {**one, "group": "b"}], support_groups=1, threshold=2
            ),
            "fewer origins than counted": claim("c1", support_groups=2, threshold=2),
        }
        for name, item in broken.items():
            with self.subTest(name):
                self.answer = (0, encode(packet(claims=[item])), b"")
                self.refused("Incompatible Cortex answer to `cortex context`")

    def test_another_version_or_what_is_not_current_is_an_error(self):
        withdrawn = element("n1", state="withdrawn")
        against = element("o1", state="withdrawn", disputes=["c1"])
        halved = claim("c1", text_bytes=900)
        broken = {
            "version 2": packet(schema_version=2),
            "version true": packet(schema_version=True),
            "note withdrawn": packet(notes=[withdrawn]),
            "objection withdrawn": packet(
                claims=[claim("c1", objections=["o1"])], objections=[against]
            ),
            "claim not whole": packet(claims=[halved]),
            "pending withdrawn": packet(
                pending=[element("p1", state="withdrawn", first_line="x", kind="note")]
            ),
            "one id twice": packet(notes=[element("n1"), element("n1")]),
        }
        for name, data in broken.items():
            with self.subTest(name):
                self.answer = (0, encode(data), b"")
                self.refused("Incompatible Cortex answer to `cortex context`")

    def test_a_command_that_hangs_is_not_replaced(self):
        self.answer = subprocess.TimeoutExpired("node", 1)
        with self.assertRaises(subprocess.TimeoutExpired):
            recall.recall("fig")
        self.assertEqual(self.old, [])

    def test_what_is_not_a_task_does_not_ask_for_context(self):
        with (
            patch("s2.recall.known_notes", return_value=({}, set(), set(), None, False, [], 0)),
            patch("s2.proposals.move_labels", return_value={}),
        ):
            for query in (None, "[labels]", "[fact]", " [decision] "):
                with self.subTest(query=query), patch("s2.recall.choose", return_value=[]):
                    if query and query.strip() != "[labels]":
                        rows = {k: [] for k in recall.CLASSES}
                        with patch("s2.recall.known_notes") as known:
                            known.return_value = (rows, set(), set(), None, False, [], 0)
                            out = recall.recall(query)
                    else:
                        out = recall.recall(query)
                    self.assertNotIn("reduced_context", out)
        self.assertEqual(self.commands, [])

    def test_an_intention_that_was_cut_says_so(self):
        words = "fig " * 300
        out = self.given(full_packet(), words)
        self.assertIn(f"first 1024 of {len(words.strip())} bytes", out["intent_cut"])
        self.assertEqual(len(self.requests[0]["intent"].encode()), 1023)
        # In bytes, not in characters, and never half of one.
        self.assertIn(
            "first 1024 of 1200 bytes", self.given(full_packet(), "ñ" * 600)["intent_cut"]
        )
        self.assertNotIn("intent_cut", self.given(full_packet(), "a" * 1024))

    def test_what_waits_is_given_as_its_first_line_which_may_be_cut(self):
        note = element("p1", state="condition_not_met", first_line="Water the fig", kind="note")
        untold = element("p2", state="condition_not_met", first_line=None, kind="claim")
        due = element("p3", state="due", first_line="Prune the fig", kind="intention")
        out = self.given(packet(pending=[note, untold, due]))
        for number, ident in ((0, "p1"), (2, "p3")):
            part = out["pending"][number]["part"]
            self.assertIn("first line", part)
            self.assertIn("may be cut", part)
            self.assertIn(f"./savia memory read {ident}", part)
        self.assertNotIn("part", out["pending"][1])

    def test_a_claim_and_its_objection_go_together_or_not_at_all(self):
        data = packet(
            claims=[claim("c1", "A" * 90, objections=["o1"])],
            objections=[element("o1", "B" * 90, disputes=["c1"])],
            notes=[element("n1", "C" * 90)],
        )
        for budget in range(0, 400, 10):
            with self.subTest(budget=budget):
                out = self.given(data, budget=budget)
                got = (len(out.get("claims", [])), len(out.get("objections", [])))
                self.assertIn(got, ((0, 0), (1, 1)))
                shown = sum(got) + len(out["notes"])
                self.assertEqual(shown + out.get("omitted", {}).get("elements", 0), 3)
                texts = [x["claim"] for x in out.get("claims", [])]
                texts += [x["text"] for x in out["notes"] + out.get("objections", [])]
                self.assertLessEqual(sum(map(len, texts)), budget)

    def test_what_was_left_out_is_counted_and_not_called_sufficient(self):
        data = packet(notes=[element(f"n{i}", "D" * 100) for i in range(4)])
        data["coverage"]["left_out"] = 3
        out = self.given(data, budget=250)
        self.assertEqual(len(out["notes"]), 2)
        self.assertEqual(out["omitted"], {"elements": 5, "by_cortex": 3, "by_budget": 2})
        self.assertEqual(out["context"]["state"], "insufficient")
        self.assertIn("did_not_fit", out["context"]["reasons"])

    def test_the_limit_of_results_holds(self):
        out = self.given(packet(notes=[element(f"n{i}") for i in range(5)]), limit=1)
        self.assertEqual((len(out["notes"]), out["omitted"]["by_budget"]), (2, 3))

    def test_a_note_of_another_project_is_filtered_with_what_goes_with_it(self):
        data = full_packet()
        data["objections"] = [element("o1", "[project:garden] Secret hose.", disputes=["c1"])]
        out = self.given(data)
        said = json.dumps(out)
        self.assertNotIn("Secret", said)
        self.assertNotIn("August", said)
        self.assertNotIn("omitted", out)
        self.assertEqual([n["id"] for n in out["notes"]], ["n1"])
        alone = self.given(packet(notes=[element("n1", "[project:garden] Secret hose.")]))
        self.assertEqual((alone["matched"], alone["context"]["state"]), (False, "insufficient"))

    def test_a_lesson_that_lost_its_source_is_not_repeated(self):
        data = packet(
            claims=[
                claim(
                    "c1",
                    support=[{"group": "a", "sources": [{"id": "l1", "source_ref": "savia2:t1"}]}],
                )
            ],
            notes=[element("l1", "[method:x] Withdrawn words.", source_ref="savia2:t1")],
            pending=[
                element(
                    "l2",
                    source_ref="savia2:t1",
                    state="condition_not_met",
                    first_line="Withdrawn words.",
                    kind="note",
                )
            ],
        )
        with patch("s2.recall.lost_sources", return_value={"savia2:t1"}):
            out = self.given(data)
        said = json.dumps(out)
        self.assertNotIn("Withdrawn words", said)
        self.assertNotIn("August", said)
        self.assertEqual(out["notes"][0]["text"], recall.LOST)
        self.assertNotIn("claims", out)
        self.assertIn("not a rule in force", out["gaps"][0]["status"])


@needs_node
class ReducedByMemory(Fresh):
    def test_the_built_in_cortex(self):
        setup.answer("memory", "own")
        saved([{"text": "The fig is ripe.", "source": "t"}])
        out = mem.recall("fig")
        self.assertIn("Reduced context", out["reduced_context"])
        self.assertIn("The fig is ripe.", out["notes"][0]["text"])

    def test_a_folder_of_markdown(self):
        dome = self.root / "dome"
        dome.mkdir()
        (dome / "fig.md").write_text("The fig is ripe.\n")
        setup.answer("memory", f"dome:{dome}")
        out = mem.recall("fig")
        self.assertIn("Reduced context", out["reduced_context"])
        self.assertIn("ripe", json.dumps(out["notes"]))


@needs_node
@needs_public
class ContextOfARealCortex(Projected):
    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")
        components.use("cortex", repo=EDITION)
        if not components.state()["in_use"]["cortex"].get("context"):
            self.skipTest("SAVIA2_TEST_CORTEX is not a Cortex with `cortex context`")

    def command(self, *args, body=None):
        cfg = ct.configuration()
        cmd = [*ct.node(), str(Path(EDITION) / "src/cli.ts"), args[0], args[1], *ct.paths(cfg)]
        done = subprocess.run(
            [*cmd, *args[2:]],
            input=None if body is None else encode(body),
            capture_output=True,
            env=ct.environment(cfg),
            timeout=HANG,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-400:])
        return done.stdout

    def claim(self, statement, support, threshold=1, against=()):
        body = {
            "statement": statement,
            "threshold": threshold,
            "support": [{"record_id": i, "group": f"g{n}"} for n, i in enumerate(support)],
            "contradiction": [{"record_id": i, "group": "other"} for i in against],
            "idempotency_key": statement,
        }
        return json.loads(self.command("claims", "add", "--json", body=body))["claim_id"]

    def fill(self):
        texts = (
            "Figs were picked in August.",
            "This year the figs ripened in July.",
            "Water the fig at dawn.",
            "The tap for the fig is open.",
            "The fig jam needs lemon.",
        )
        ids = self.outside(*({"text": t, "project": "kitchen"} for t in texts))
        self.outside({"text": "The fig of the garden.", "project": "garden"})
        self.claim("Pick the figs in August.", ids[:1], against=ids[1:2])
        self.claim("Fig jam keeps a year.", ids[4:5], threshold=2)
        cfg = ct.configuration()
        cmd = [*ct.node(), str(Path(EDITION) / "src/cli.ts"), "depends", "add", *ct.paths(cfg)]
        done = subprocess.run([*cmd, ids[2], ids[3]], capture_output=True, timeout=HANG)
        self.assertEqual(done.returncode, 0, done.stderr[-400:])
        return ids

    def withdraw(self, ident):
        ct.invoke(ct.configuration(), "batch", contracts.batch([], [(ident, 1)]))

    def test_the_packet_of_a_task_comes_whole(self):
        ids = self.fill()
        self.withdraw(ids[3])
        with self.project("garden"), self.project("kitchen"):
            out = mem.recall("water the fig at dawn and pick figs for the jam", budget=6000)
        self.assertEqual([c["claim"] for c in out["claims"]], ["Pick the figs in August."])
        self.assertEqual(out["claims"][0]["disputed_by"], [o["id"] for o in out["objections"]])
        self.assertIn(ids[2], [p["id"] for p in out["pending"]])
        self.assertTrue(out["gaps"])
        self.assertNotIn("garden", json.dumps(out))
        self.assertNotIn("reduced_context", out)

    def test_what_was_withdrawn_does_not_come_back_by_any_way(self):
        ids = self.fill()
        # The sentence of the claim is the reason the note is cited; the note goes with its words.
        self.withdraw(ids[0])
        with self.project("kitchen"):
            outputs = [
                mem.recall("pick and water the figs", budget=6000),
                mem.recall("figs were picked", budget=6000),
                mem.recall(),
                mem.recall("[other]"),
                mem.view(ids[0]),
                mem.search("figs picked"),
                mem.search("figs picked", rank=True),
            ]
        for number, out in enumerate(outputs):
            with self.subTest(number):
                self.assertNotIn("were picked", json.dumps(out))

    def spied(self, work):
        ran, run = [], ct.subprocess.run

        def spy(cmd, **kw):
            ran.append(cmd)
            return run(cmd, **kw)

        with patch("s2.transport.subprocess.run", spy):
            return work(), ran

    def plums(self):
        self.outside(
            {"text": "The plum is ours.", "project": "kitchen"},
            {"text": "The plum is for everybody."},
            {"text": "[project:kitchen] [lesson] The plum needs sun."},
            {"text": "The plum of the garden.", "project": "garden"},
        )

    def test_nothing_that_the_words_find_is_left_out(self):
        self.plums()
        with self.project("garden"), self.project("kitchen"):
            out, ran = self.spied(lambda: mem.recall("plum"))
        self.assertEqual(
            sorted(n["text"] for n in out["notes"]),
            [
                "The plum is for everybody.",
                "The plum is ours.",
                "[project:kitchen] [lesson] The plum needs sun.",
            ],
        )
        self.assertEqual(len(ran), 2)

    def test_two_readings_also_when_nothing_matches(self):
        self.plums()
        with self.project("kitchen"):
            out, ran = self.spied(lambda: mem.recall("xylophone"))
        self.assertFalse(out["matched"])
        self.assertEqual(len(out["notes"]), 3)
        self.assertEqual(len(ran), 2)

    def test_how_keeps_the_dispute_and_forgets_what_is_withdrawn(self):
        ids = self.fill()
        with self.project("kitchen"):
            out = ways.how("pick the figs in August")
            self.assertEqual(out["unsettled"]["state"], "disputed")
            self.assertEqual([o["id"] for o in out["unsettled"]["objections"]], [ids[1]])
            self.withdraw(ids[1])
            out = ways.how("pick the figs in August")
        said = json.dumps(out)
        self.assertNotIn("July", said)
        self.assertNotIn(ids[1], said)
        self.assertNotIn("objections", out.get("unsettled", {}))

    def answer(self, *args):
        """One public command of this profile and project, whatever its result."""
        done = subprocess.run([str(ROOT / "savia"), *args], capture_output=True, timeout=HANG)
        return parse(done.stdout or done.stderr)

    def withdrawn_by_the_person(self, ident):
        (asked,) = self.answer("memory", "withdraw", ident, "--version", "1", "--reason", "Gone")[
            "proposals"
        ]
        self.assertTrue(
            self.answer("memory", "approve", asked["id"], "--digest", asked["digest"])["verified"]
        )

    def test_bound_criteria_and_constraints_with_the_context_of_the_task(self):
        """From end to end, by the public commands, with everything the packet gives."""
        self.fill()
        here = {"project": "kitchen"}
        preference, fact = self.outside(
            {"text": "Lamps work offline, zebrapreference.", "kind": "preference", **here},
            {"text": "The lamp offer lasts a week.", "kind": "fact", **here},
        )
        draft = self.root / "draft.txt"
        draft.write_text("The first lamp offer.\n")
        create = ["task", "create", "meeting-agreements", "Choose a lamp offer", "--because", "x"]
        create += ["--criterion", "One offer", "--source", fact, "--affects", "p-b"]

        def reviewed():
            ident = self.answer(*create, "--decided-by", ref)["id"]
            self.answer("task", "delegate", ident)
            digest = self.answer("task", "deliver", ident, str(draft))["sha256"]
            given = ["--sha", digest, "--by", "other", "--proof", "c1=Line 1."]
            return ident, self.answer("task", "review", ident, *given)

        with self.project("kitchen"):
            self.assertIn("claims", self.answer("memory", "recall", "pick the figs in August"))
            context = self.answer("memory", "recall", "lamps work offline")
            self.assertIn("context", context)
            (given,) = [n for n in context["notes"] if "zebrapreference" in n["text"]]
            self.assertNotIn("found_by", given, "it comes in the packet")
            self.assertNotIn("kind", given)
            # The packet does not say the class of its notes: the preference is offered anyway.
            preview = self.answer(*create)
            (ref,) = [r["ref"] for r in preview["would_bind"] if "zebrapreference" in r["text"]]
            self.assertEqual(len(preview["would_bind"]), 1, "a fact is never a criterion")
            ident, out = reviewed()
            (row,) = out["learned"]["proposals"]
            self.answer("memory", "approve", row["id"], "--digest", row["digest"])
            (constraint,) = self.outside(
                {"text": "[constraint:p-b] No evening calls.", "project": "kitchen"}
            )
            held, out = reviewed()
            self.assertEqual(
                (out["state"], out["constraints"][0]["reference"]),
                ("unresolved_constraint", constraint),
            )
            shown = self.answer("task", "show", held)
            self.assertEqual([b["id"] for b in shown["bound"]], [preference])
            self.assertFalse(shown["viable"])
            # The lesson that the context gives says that its task is held, as every way out does.
            for args in (("memory", "recall", "offer review passed"), ("how", "lamp offer review")):
                said = json.dumps(self.answer(*args))
                self.assertIn("unresolved_constraint, not viable", said, args)
            self.withdrawn_by_the_person(preference)
            for args in (
                ("memory", "recall", "lamps that work offline"),
                ("memory", "recall", "offer review passed"),
                ("how", "lamps that work offline"),
                ("memory", "pending"),
                ("start",),
                ("task", "show", held),
                ("task", "show", ident),
                ("memory", "impact", preference),
                create,
            ):
                self.assertNotIn("zebrapreference", json.dumps(self.answer(*args)), args)
            self.assertFalse(self.answer("task", "show", held)["valid"])

    def test_the_criterion_behind_a_claim_is_offered_and_holds_the_task(self):
        """The words may find the claim and not the note that supports it."""
        here = {"project": "kitchen"}
        (preference,) = self.outside(
            {"text": "Quiet lamps are preferred, zebrapreference.", "kind": "preference", **here}
        )
        self.claim("Buy quiet lamps.", [preference])
        draft = self.root / "draft.txt"
        draft.write_text("The first lamp offer.\n")
        create = ["task", "create", "meeting-agreements", "Choose a lamp offer", "--because", "x"]
        create += ["--criterion", "One offer"]
        with self.project("kitchen"):
            for reading in (("memory", "recall", "buy"), ("how", "buy")):
                with self.subTest(reading=reading[0]):
                    (ct.home() / basis.FILE).unlink(missing_ok=True)
                    said = json.dumps(self.answer(*reading))
                    self.assertIn("Buy quiet lamps.", said)
                    self.assertNotIn("zebrapreference", said, "only the claim is told")
                    preview = self.answer(*create)
                    self.assertIn("would_bind", preview)
                    (row,) = preview["would_bind"]
                    self.assertIn("zebrapreference", row["text"])
            ident = self.answer(*create, "--decided-by", row["ref"])["id"]
            self.withdrawn_by_the_person(preference)
            self.assertFalse(self.answer("task", "show", ident)["valid"])

    def test_one_task_without_a_project_is_one_reading(self):
        self.fill()
        ran, run = [], ct.subprocess.run

        def spy(cmd, **kw):
            ran.append(cmd)
            return run(cmd, **kw)

        with patch("s2.transport.subprocess.run", spy):
            mem.recall("pick the figs")
        self.assertEqual(len(ran), 1)
        self.assertIn("context", ran[0])

    def test_an_edition_adopted_before_is_told_to_be_rehearsed_again(self):
        self.fill()
        now = {**components.state()["in_use"]["cortex"]}
        del now["context"]
        with (
            patch("s2.components.ready", return_value=now),
            patch("s2.components.state", return_value={"in_use": {"cortex": now}}),
        ):
            out = mem.recall("figs")
        self.assertIn("component use cortex", out["reduced_context"])
