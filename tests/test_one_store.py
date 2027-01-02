"""One store for every program of the person, and corrections that keep what a note said before.

The built-in Cortex neither says where the default memory is nor keeps history: with it, `cortex where`
is answered here. Point SAVIA2_TEST_CORTEX at a copy of one that does both to run the rest.
"""

import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_fields import EDITION, Projected, concluded
from test_memory import needs_node
from test_savia import HANG, must, saved, yes

from s2 import brains, cli, components, consent, contracts, projects, proposals, setup, start
from s2 import memory as mem
from s2 import transport as ct
from s2.base import ROOT, Stop, encode, home, sha

THEIRS = {"principal": "person", "namespace": "personal"}
DATE = "2026-01-05T10:00:00.000Z"


def tree(folder):
    """Every file of a folder with its content."""
    files = sorted(p for p in Path(folder).rglob("*") if p.is_file())
    return {str(p): sha(p.read_bytes()) for p in files}


def observed(text, key, **more):
    row = {"text": text, "source_ref": "other:1", "observed_at": DATE, "idempotency_key": key}
    return {**row, **more}


# Another program concludes each note from the one before it. Only the store of Cortex takes a claim.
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
  {statement: 'So it is.', support, idempotency_key: 'claim-' + ids.join()})
store.close()
"""


def conclude(*ids):
    """Each note is derived from the one before it, as another program declares it."""
    cfg = ct.configuration()
    cmd = [*ct.node(), "--input-type=module", "-e", CONCLUDE, str(Path(cfg["repo"]) / "src")]
    done = subprocess.run(
        [*cmd, *ct.paths(cfg), *ids], env=ct.environment(cfg), capture_output=True, timeout=30
    )
    if done.returncode:
        raise AssertionError(done.stderr[-500:])


def chain(testcase, source):
    """Two notes of another program, concluded from `source` and from one another, with more labels
    than Savia2 asks the memory for.
    """
    labels = "[project:x] [fact] [shared] [lesson]"
    texts = [f"{labels} The jar is full.", f"{labels} The lid is shut."]
    notes = [observed(t, f"derived{n}") for n, t in enumerate(texts)]
    body = {"schema_version": 1, "observe": notes, "retire": []}
    rows = ct.invoke(ct.configuration(), "batch", body)[0]["observe"]
    conclude(source, *(r["record_id"] for r in rows))
    return [r["record_id"] for r in rows]


def refused_again(testcase, derived):
    """The notes concluded from the source went with it, and none of their phrases comes back."""
    for ident in derived:
        testcase.assertEqual(mem.view(ident)["state"], "withdrawn")
    for text in ("The jar is full.", "[decision] The lid is shut."):
        with testcase.subTest(text=text):
            out = yes(mem.remember([{"text": text, "source": "u"}]))
            testcase.assertFalse(out["verified"], out)
            testcase.assertIn("withdrawn", out["reason"].lower())


class Base(Projected):
    def setUp(self):
        super().setUp()
        self.main = self.root / "main"
        env = {
            "CORTEX_HOME": str(self.main),
            "CORTEX_STATE_DIR": "",
            "XDG_DATA_HOME": "",
            "XDG_STATE_HOME": "",
        }
        env = patch.dict(os.environ, env)
        env.start()
        self.addCleanup(env.stop)

    def theirs(self):
        """The default memory, as another program opens it."""
        cfg = ct.synthetic(self.main, ct.engine()["repo"])
        return {**cfg, "keys": str(self.root / ".local/state/savia-cortex")}

    def default(self, *texts):
        """A default memory that another program made and wrote."""
        self.main.mkdir(mode=0o700)
        (self.main / "scope.json").write_bytes(encode(THEIRS))
        cfg = self.theirs()
        ct.invoke(cfg, "init", {})
        if texts:
            notes = [observed(t, f"k{n}") for n, t in enumerate(texts)]
            ct.invoke(cfg, "batch", {"schema_version": 1, "observe": notes, "retire": []})

    def options(self):
        return setup.progress()["next"]["options"]

    def begun(self, hook=False):
        """What the session gets, by the command line."""
        if not hook:
            return cli.begin(SimpleNamespace(hook=False))
        out = io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            patch("sys.stdin", SimpleNamespace(isatty=lambda: True)),
        ):
            cli.begin(SimpleNamespace(hook=True))
        return out.getvalue()


class Published(unittest.TestCase):
    """What SECURITY.md has to say of the default memory."""

    def test_security_says_that_creating_it_runs_the_installer_and_who_reads_it(self):
        said = " ".join((ROOT / "SECURITY.md").read_text(encoding="utf-8").split())
        for words in (
            "`scripts/install_local.sh`",
            "does not download them",
            "Every program connected to the default memory can read all of it",
            "work data only",
        ):
            self.assertIn(words, said)

    def test_c4_no_page_says_that_an_edition_read_by_its_server_cannot_tell(self):
        for name in ("SECURITY.md", "docs/MEMORY.md"):
            said = " ".join((ROOT / name).read_text(encoding="utf-8").split())
            with self.subTest(name):
                self.assertNotIn("which cannot tell what was concluded", said)
                self.assertIn("asks the edition", said)


@needs_node
class Told(Base):
    """What Savia2 does with the answer of Cortex, whichever edition gives it."""

    def setUp(self):
        super().setUp()
        self.lost = False
        found = patch("s2.transport.where", side_effect=lambda *_: self.where())
        found.start()
        self.addCleanup(found.stop)

    def where(self):
        db = self.main / "cortex.sqlite"
        return {
            "exists": db.is_file(),
            "lost": self.lost,
            "home": str(self.main),
            "scope_file": str(self.main / "scope.json"),
            "database": str(db),
            "keys": str(self.root / ".local/state/savia-cortex"),
        }

    def test_c1_the_default_memory_is_the_first_option_and_the_recommended_one(self):
        self.default()
        first, *rest = self.options()
        self.assertEqual(first["value"], "default")
        for words in ("recommended", "work data", "every connected program", str(self.main)):
            self.assertIn(words, first["label"])
        self.assertIn("own", [o["value"] for o in rest])
        self.assertFalse([o for o in rest if "recommended" in o["label"]])

    def test_c4_nor_what_was_concluded_from_a_note_of_the_shared_memory(self):
        """It is not exported, but its cascade is noted all the same."""
        phrase = "The spare key is in the blue jar"
        self.default()
        setup.answer("memory", "default")
        rows = [
            {"text": t, "source": "t"} for t in ("A jar", "[fact][shared][fact][fact] " + phrase)
        ]
        source, drawn = (r["record_id"] for r in saved(rows)["observe"])
        concluded(ct.configuration(), source, drawn)
        must(mem.change([], source, 1, "wrong"))
        self.assertFalse(yes(mem.remember([{"text": phrase, "source": "u"}]))["verified"])

    def test_c1_without_one_it_is_offered_to_create_it(self):
        first, *rest = self.options()
        self.assertEqual(first["value"], "new-default")
        for words in ("recommended", "work data", "every connected program"):
            self.assertIn(words, first["label"])
        self.assertIn("own", [o["value"] for o in rest])
        self.assertFalse(self.main.exists())
        self.assertFalse(home().exists())

    def test_c1_the_same_folder_is_not_offered_twice(self):
        self.main = self.root / "savia-cortex"
        self.default()
        self.assertNotIn(f"cortex:{self.main}", [o["value"] for o in self.options()])

    def test_c1_one_that_lost_its_database_is_not_created_again(self):
        self.lost = True
        step = setup.progress()["next"]
        values = [o["value"] for o in step["options"]]
        self.assertFalse({"default", "new-default"} & set(values))
        self.assertIn("lost its database", step["problem"])
        self.assertRaisesRegex(Stop, "lost its database", setup.answer, "memory", "new-default")

    def test_c1_a_cortex_that_does_not_say_it_leaves_the_question_as_it_was(self):
        with patch("s2.transport.where", return_value=None):
            values = [o["value"] for o in self.options()]
            self.assertRaisesRegex(Stop, "does not say", setup.answer, "memory", "default")
        self.assertEqual(values, ["own", "cortex:PATH", "dome:PATH"])

    def test_c1_choosing_it_makes_no_base_beside_and_changes_no_file_of_it(self):
        self.default("The mint is fresh.")
        before = tree(self.main)
        setup.answer("memory", "default")
        self.assertEqual(tree(self.main), before)
        self.assertFalse((home() / "cortex").exists())
        saved([{"text": "The thyme is dry.", "source": "t"}])
        found = ct.invoke(self.theirs(), "search", {"query": "thyme", "limit": 5})[0]["hits"]
        self.assertEqual(len(found), 1)
        self.assertEqual(json.loads((self.main / "scope.json").read_bytes()), THEIRS)

    def test_c1_savia2_signs_what_it_saves_with_its_own_name(self):
        self.default()
        setup.answer("memory", "default")
        scope = json.loads(Path(ct.paths(ct.configuration())[0]).read_bytes())
        self.assertEqual(scope, {**THEIRS, "principal": "savia2-local"})

    def test_c1_an_identity_that_expires_keeps_its_date(self):
        self.default()
        dated = {**THEIRS, "expires_at": "2099-01-01T00:00:00.000Z"}
        (self.main / "scope.json").write_bytes(encode(dated))
        setup.answer("memory", "default")
        scope = json.loads(Path(ct.paths(ct.configuration())[0]).read_bytes())
        self.assertEqual(scope["expires_at"], dated["expires_at"])

    def test_c1_no_space_of_its_own_appears_without_choosing_it(self):
        self.default()
        with self.assertRaisesRegex(Stop, "savia setup"):
            ct.prepare()
        self.assertFalse((home() / "cortex").exists())

    def test_c1_it_can_be_connected_by_command(self):
        self.default("The mint is fresh.")
        args = SimpleNamespace(own=False, home=None, database=None, dome=None, server=None)
        args.shared, args.name, args.default = True, "work", True
        self.assertEqual(cli.attach(args)["memory"], "work")
        self.assertEqual(brains.current(), "work")
        self.assertTrue(mem.search("mint")["references"])

    def test_c2_who_has_an_own_space_keeps_it_and_is_told_of_the_other(self):
        self.default("The mint is fresh.")
        setup.answer("memory", "own")
        saved([{"text": "The thyme is dry.", "source": "t"}])
        before = tree(self.main), tree(home() / "cortex")
        said = self.begun()
        self.assertEqual(said["memory"]["notes"][0]["text"], "[shared] The thyme is dry.")
        self.assertNotIn("mint", json.dumps(said))
        told = said["default_memory"]
        self.assertEqual(told["home"], str(self.main))
        self.assertIn("join_stores.ts summary --to", told["join"])
        self.assertIn("nothing was joined, moved or deleted", told["state"].lower())
        self.assertIn(str(home() / "cortex/cortex.sqlite"), shlex.split(told["join"]))
        self.assertEqual((tree(self.main), tree(home() / "cortex")), before)

    def test_c2_the_session_hook_says_it_too(self):
        self.default()
        setup.answer("memory", "own")
        said = self.begun(hook=True)
        self.assertIn("join_stores.ts", said)
        self.assertEqual(json.loads(said.splitlines()[1])["memory"]["name"], "main")

    def test_c2_nothing_is_said_when_there_is_nothing_to_join(self):
        setup.answer("memory", "own")
        self.assertNotIn("default_memory", self.begun())
        self.default()
        setup.answer("memory", "default")
        self.assertNotIn("default_memory", self.begun())

    def test_c2_a_failure_to_know_it_never_stops_the_start(self):
        setup.answer("memory", "own")
        for error in (Stop("no"), OSError(), ValueError()):
            with (
                self.subTest(error=error),
                patch("s2.transport.where", side_effect=error),
            ):
                self.assertEqual(self.begun()["memory"]["state"], "available")
                self.assertIn('"savia2"', self.begun(hook=True))

    def test_c2_changing_to_the_default_one_says_where_the_former_notes_are(self):
        self.default()
        setup.answer("memory", "own")
        saved([{"text": "The thyme is dry.", "source": "t"}])
        before = tree(home() / "cortex")
        done = setup.answer("memory", "default")["done"]
        self.assertIn(str(home() / "cortex"), done["left_as_it_was"])
        self.assertIn("join_stores.ts", done["join"])
        self.assertEqual(tree(home() / "cortex"), before)

    REFUSED = "every connected program"

    def test_c3_it_is_neither_copied_nor_recovered(self):
        self.default("The mint is fresh.")
        setup.answer("memory", "default")
        before = tree(self.main)
        for args in (["backup"], ["restore"], ["restore", "manual-1.zip"]):
            with self.subTest(args=args), patch("sys.argv", ["savia", "memory", *args]):
                err = io.TextIOWrapper(io.BytesIO())
                with patch("sys.stderr", err):
                    self.assertEqual(cli.main(), 2)
                said = err.buffer.getvalue().decode()
                self.assertIn(self.REFUSED, said)
                self.assertIn("--default", said)
        self.assertRaisesRegex(Stop, self.REFUSED, mem.backup)
        self.assertEqual(mem.daily_copies(), {})
        mem.safety_copies(ct.ENGINE)
        self.assertFalse(list(home().glob("backups/*/*")))
        self.assertEqual(tree(self.main), before)

    def test_c3_nor_when_it_was_connected_by_its_folder(self):
        self.default("The mint is fresh.")
        setup.answer("memory", f"cortex:{self.main}")
        self.assertRaisesRegex(Stop, self.REFUSED, mem.backup)
        # A connection made before Savia2 asked for it.
        data = brains.table()
        data["brains"]["main"].pop("shared")
        brains.put("main", data["brains"]["main"], True)
        with self.assertRaisesRegex(Stop, self.REFUSED):
            ct.only_ours()
        mem.safety_copies(ct.ENGINE)
        self.assertFalse(list(home().glob("backups/*/*")))

    def before(self):
        """The default memory, connected by its folder when no edition said that it was the default."""
        with patch("s2.transport.where", return_value=None):
            setup.answer("memory", f"cortex:{self.main}")
        self.assertNotIn("shared", brains.entry("main"))

    def test_c3_one_connected_before_is_not_exported(self):
        self.default("The mint is fresh.")
        self.before()
        with self.assertRaisesRegex(Stop, self.REFUSED):
            ct.invoke(ct.configuration(), "export", {})

    def test_c3_a_failure_to_know_it_never_stops_the_memory(self):
        self.default("The mint is fresh.")
        self.before()
        for error in (Stop("no"), OSError(), subprocess.TimeoutExpired("node", 18)):
            with self.subTest(error=error), patch("s2.transport.where", side_effect=error):
                self.assertTrue(mem.search("mint")["references"])

    def test_c3_the_other_ones_are_copied_as_before(self):
        setup.answer("memory", "own")
        saved([{"text": "The thyme is dry.", "source": "t"}])
        ct.only_ours()
        self.assertTrue(Path(mem.backup()["file"]).is_file())

    def test_c5_a_project_with_its_own_memory_stays_apart(self):
        self.default("The mint is fresh.")
        setup.answer("memory", "default")
        ct.attach("client", "own")
        repo = self.root / "client"
        repo.mkdir()
        projects.add("client", [repo], "client")
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "client"}):
            ct.prepare()
            saved([{"text": "The rent is due.", "source": "t"}])
            said = json.dumps(self.begun())
            self.assertIn("rent", said)
            self.assertNotIn("mint", said)
            # It is apart on purpose: nobody is told to join it.
            self.assertNotIn("default_memory", said)
            self.assertTrue(Path(mem.backup()["file"]).is_file())
        self.assertFalse(mem.search("rent")["references"])
        self.assertTrue(mem.search("mint")["references"])
        hits = ct.invoke(self.theirs(), "search", {"query": "rent", "limit": 5})[0]["hits"]
        self.assertEqual(hits, [])

    def test_c5_nor_is_it_told_to_be_joined_beside_an_own_space(self):
        self.default()
        setup.answer("memory", "own")
        ct.attach("client", "own")
        repo = self.root / "client"
        repo.mkdir()
        projects.add("client", [repo], "client")
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "client"}):
            ct.prepare()
            self.assertNotIn("default_memory", self.begun())


@needs_node
class Adopting(Base):
    """A new edition opens the databases. Only what is surely not the default memory is copied."""

    def setUp(self):
        super().setUp()
        # An edition that, like the built-in one, does not say where the default memory is.
        self.plain = self.root / "plain"
        shutil.copytree(ct.ENGINE, self.plain, ignore=shutil.ignore_patterns("node_modules"))

    def copied(self):
        return sorted(p.parent.name for p in home().glob("backups/*/engine-*"))

    def test_c3_a_folder_is_not_copied_when_no_edition_can_tell(self):
        self.default("The mint is fresh.")
        setup.answer("memory", f"cortex:{self.main}")
        before = tree(self.main)
        said = components.use("cortex", repo=str(self.plain))["cortex"]["not_copied"]
        self.assertEqual(self.copied(), [])
        self.assertEqual(tree(self.main), before)
        for words in ("Not copied", "main", "default memory of all your programs", "can tell"):
            self.assertIn(words, said)
        self.assertNotIn("\n", said)
        # Also for who did not ask for the change: the next start says it, once.
        self.assertIn(said, json.dumps(self.begun()))
        self.assertNotIn(said, json.dumps(self.begun()))

    def test_c3_nor_when_cortex_returns_to_the_built_in_one(self):
        self.default("The mint is fresh.")
        setup.answer("memory", f"cortex:{self.main}")
        components.use("cortex", repo=str(self.plain))
        said = components.drop("cortex")["cortex"]["not_copied"]
        self.assertEqual(self.copied(), [])
        self.assertIn("can tell", said)

    def test_c3_an_own_space_is_copied_as_before(self):
        setup.answer("memory", "own")
        saved([{"text": "The thyme is dry.", "source": "t"}])
        out = components.use("cortex", repo=str(self.plain))
        self.assertEqual(len(self.copied()), 1)
        self.assertNotIn("not_copied", out["cortex"])


@needs_node
class WithoutHistory(Base):
    """The built-in Cortex: correcting erases the old text, as always, and the proposal says so."""

    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")

    def test_c1_the_built_in_cortex_does_not_say_where_it_is(self):
        self.assertIsNone(ct.where())
        self.assertNotIn("where", ct.engine())

    def note(self, text="The fig is ripe."):
        return saved([{"text": text, "source": "t"}])["observe"][0]["record_id"]

    def test_c4_the_proposal_says_that_the_old_text_is_erased(self):
        ident = self.note()
        done = mem.change([{"text": "The fig is dry.", "source": "t"}], ident, 1, "It dried")
        (asked,) = done["proposals"]
        self.assertIn("erased", asked["old_text"])
        self.assertIn("old_text", done["next"])
        self.assertIn("erased", proposals.pending()["proposals"][0]["old_text"])
        out = must(done)
        self.assertEqual(out["retire"][0]["state"], "withdrawn")
        self.assertEqual(mem.view(ident)["state"], "withdrawn")

    def test_c4_a_withdrawal_says_that_it_has_no_earlier_versions(self):
        (asked,) = mem.change([], self.note(), 1, "wrong")["proposals"]
        self.assertEqual(asked["earlier_versions_erased"], 0)
        self.assertIn("erased", asked["old_text"])

    def test_c4_it_replaces_one_note_at_a_time(self):
        one, two = self.note(), self.note("The kettle is red.")
        new = [{"text": "The fig and the kettle.", "source": "t"}]
        with self.assertRaisesRegex(Stop, "keeps no history"):
            mem.change(new, one, 1, "Together", [(two, 1)])
        self.assertEqual(proposals.stored()[0], [])

    def test_c4_what_goes_in_cascade_does_not_come_back_after_a_correction(self):
        ident = self.note()
        derived = chain(self, ident)
        must(mem.change([{"text": "The fig is dry.", "source": "t"}], ident, 1, "It dried"))
        refused_again(self, derived)

    def test_c4_what_goes_in_cascade_does_not_come_back_after_a_withdrawal(self):
        ident = self.note()
        derived = chain(self, ident)
        must(mem.change([], ident, 1, "wrong"))
        refused_again(self, derived)

    def test_c4_the_digest_of_a_correction_is_the_one_it_always_had(self):
        ident = self.note()
        mem.change([{"text": "The fig is dry.", "source": "t"}], ident, 1, "It dried")
        ((rec,), _) = proposals.stored()
        self.assertEqual(set(rec["retire"]), {"id", "version", "reason", "text"})


HISTORY = bool(EDITION) and (Path(EDITION) / "src/history.ts").is_file()
needs_history = unittest.skipUnless(HISTORY, "SAVIA2_TEST_CORTEX is not a Cortex with history")


@needs_node
@needs_history
class New(Base):
    """A Cortex that says where the default memory is and keeps what a note said before."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A copy, with a folder of packages: without it the installer of Cortex would use the network.
        tmp = tempfile.TemporaryDirectory(prefix="savia2 edition ")
        cls.addClassCleanup(tmp.cleanup)
        cls.edition = Path(tmp.name).resolve() / "cortex"
        shutil.copytree(EDITION, cls.edition, ignore=shutil.ignore_patterns(".git", "node_modules"))
        (cls.edition / "node_modules").mkdir()
        state = {"SAVIA2_HOME": f"{tmp.name}/state", "HOME": tmp.name, "SAVIA2_PROJECT": ""}
        with patch.dict(os.environ, state):
            components.use("cortex", repo=str(cls.edition))
            cls.entry = components.state()["in_use"]["cortex"]

    def setUp(self):
        super().setUp()
        components.update_state(lambda d: d["in_use"].update(cortex=self.entry))

    def notes(self, *texts, **more):
        rows = [{"text": t, "source": f"t:{n}", **more} for n, t in enumerate(texts)]
        return [r["record_id"] for r in saved(rows)["observe"]]

    def said(self, ident):
        return [
            (v["state"], v.get("untrusted_text")) for v in mem.view(ident, history=True)["versions"]
        ]

    def ask(self, rec, body):
        """The question of the client, as the hook reads it."""
        options = [{"label": m} for m in ("✓ Save", "✎ Change", "✗ No")]
        return consent.problem({"question": f"Shall I?\n{body}", "options": options}, rec)


class Where(New):
    def test_the_rehearsal_finds_both(self):
        self.assertEqual((self.entry["where"], self.entry["history"]), (True, True))

    def test_c1_it_is_created_only_when_chosen(self):
        self.assertEqual(self.options()[0]["value"], "new-default")
        self.assertFalse(self.main.exists())
        setup.answer("memory", "new-default")
        self.assertTrue(ct.where()["exists"])
        self.assertFalse((home() / "cortex").exists())
        self.notes("The mint is fresh.")
        self.assertTrue(mem.search("mint")["references"])

    def test_c1_creating_it_never_uses_the_network(self):
        bare = {**self.entry, "path": str(self.root / "bare")}
        (self.root / "bare/scripts").mkdir(parents=True)
        engine = {"repo": bare["path"], "mcp": False, "where": True}
        gone = {**ct.where(), "exists": False}
        with (
            patch("s2.transport.engine", return_value=engine),
            patch("s2.transport.where", return_value=gone),
            self.assertRaisesRegex(Stop, "install_local.sh"),
        ):
            setup.answer("memory", "new-default")
        self.assertFalse(self.main.exists())

    def test_c1_the_one_that_is_there_is_found(self):
        self.default()
        self.assertEqual(self.options()[0]["value"], "default")

    def test_c2_the_command_that_it_gives_works_and_changes_nothing(self):
        self.default("The mint is fresh.")
        setup.answer("memory", "own")
        self.notes("The thyme is dry.")
        told = self.begun()["default_memory"]
        before = tree(self.main), tree(home() / "cortex")
        done = subprocess.run(
            ["bash", "-c", told["join"]], capture_output=True, text=True, timeout=HANG
        )
        self.assertEqual(done.returncode, 0, done.stderr[-300:])
        self.assertIn("1", done.stdout)
        self.assertEqual((tree(self.main), tree(home() / "cortex")), before)

    def test_c3_what_another_program_saved_comes_at_the_start_with_its_door(self):
        self.default("The mint is fresh.")
        setup.answer("memory", "default")
        self.notes("The thyme is dry.")
        found = {n["text"]: n["source"] for n in start.start()["memory"]["notes"]}
        self.assertIn("direct", found["The mint is fresh."])
        self.assertIn("person", found["The mint is fresh."])
        self.assertTrue(found["The mint is fresh."].startswith("other:1"))
        self.assertNotIn("direct", found["The thyme is dry."])

    def test_c3_connected_by_its_folder_its_own_notes_are_not_of_another_program(self):
        self.default()
        cfg = {**self.theirs(), "scope_file": str(self.root / "robot.json")}
        Path(cfg["scope_file"]).write_bytes(encode({**THEIRS, "principal": "robot"}))
        note = observed("The mint is fresh.", "robot")
        ct.invoke(cfg, "batch", {"schema_version": 1, "observe": [note], "retire": []})
        setup.answer("memory", f"cortex:{self.main}")
        self.notes("The thyme is dry.")
        found = {n["text"]: n["source"] for n in start.start()["memory"]["notes"]}
        self.assertIn("saved by robot", found["The mint is fresh."])
        self.assertNotIn("saved by", found["The thyme is dry."])

    def test_c3_one_connected_before_the_edition_that_says_it_is_shared_from_then_on(self):
        components.update_state(lambda d: d["in_use"].pop("cortex"))
        self.default("The mint is fresh.")
        setup.answer("memory", f"cortex:{self.main}")
        self.assertNotIn("shared", brains.entry("main"))
        components.update_state(lambda d: d["in_use"].update(cortex=self.entry))
        cfg = {**self.theirs(), "scope_file": str(self.root / "robot.json")}
        Path(cfg["scope_file"]).write_bytes(encode({**THEIRS, "principal": "robot"}))
        note = observed("The sage is grey.", "later")
        ct.invoke(cfg, "batch", {"schema_version": 1, "observe": [note], "retire": []})
        found = {n["text"]: n["source"] for n in start.start()["memory"]["notes"]}
        self.assertIn("saved by robot, door: direct", found["The sage is grey."])
        self.assertIn("door: ", found["The mint is fresh."])
        # Nor is it copied when the engine changes.
        mem.safety_copies(self.edition)
        self.assertFalse(list(home().glob("backups/*/*")))

    def test_c3_where_it_is_is_asked_once_for_each_edition_and_place(self):
        """Every command needs it, and each question is another start of Node."""
        other = self.root / "other"
        self.default()
        shutil.copytree(self.main, other)
        setup.answer("memory", f"cortex:{other}")
        with patch("s2.transport.where", side_effect=ct.where) as asked:
            for _ in range(3):
                self.assertNotIn("shared", ct.configuration())
            self.assertLessEqual(asked.call_count, 1)
            asked.reset_mock()
            with patch.dict(os.environ, {"CORTEX_HOME": str(other)}):
                for _ in range(3):
                    self.assertTrue(ct.configuration()["shared"])
            self.assertEqual(asked.call_count, 1)
            asked.reset_mock()
            components.update_state(lambda d: d["in_use"].update(cortex=self.entry))
            for _ in range(3):
                self.assertNotIn("shared", ct.configuration())
            self.assertEqual(asked.call_count, 1)

    def test_c3_also_beyond_the_first_page_of_the_list(self):
        self.default(*(f"Rule number {n}." for n in range(5)))
        setup.answer("memory", "default")
        with patch("s2.transport.PAGE", 2):
            found = start.start()["memory"]["notes"]
        self.assertEqual(len(found), 5)
        self.assertTrue(all("direct" in n["source"] for n in found))


class Arriving(New):
    """The first edition that says where the default memory is, over a connection by folder."""

    def setUp(self):
        super().setUp()
        components.update_state(lambda d: d["in_use"].pop("cortex"))

    def copied(self):
        return list(home().glob("backups/*/engine-*"))

    def connected(self, folder):
        setup.answer("memory", f"cortex:{folder}")
        self.assertNotIn("shared", brains.entry("main"))

    def adopt(self):
        return components.use("cortex", repo=str(self.edition))["cortex"]

    def other(self):
        """A memory of the person that is not the default one."""
        self.default("The mint is fresh.")
        other = self.root / "other"
        shutil.copytree(self.main, other)
        return other

    def test_c3_the_shared_memory_is_not_copied(self):
        self.default("The mint is fresh.")
        self.connected(self.main)
        before = tree(self.main)
        out = self.adopt()
        self.assertEqual(self.copied(), [])
        self.assertEqual(tree(self.main), before)
        self.assertIn("Not copied: main", out["not_copied"])
        self.assertIn("cortex export --default", out["not_copied"])
        self.assertNotIn("can tell", out["not_copied"])

    def test_c3_a_folder_that_is_not_the_default_one_is_copied(self):
        self.connected(self.other())
        out = self.adopt()
        self.assertEqual(len(self.copied()), 1)
        self.assertNotIn("not_copied", out)

    def test_c3_nor_is_it_copied_when_the_new_edition_cannot_answer(self):
        self.default("The mint is fresh.")
        self.connected(self.main)
        real = ct.where

        def broken(*args):
            # The rehearsal looks in a place of its own.
            if os.environ.get("CORTEX_HOME") == str(self.main):
                raise Stop("no answer")
            return real(*args)

        with patch("s2.transport.where", side_effect=broken):
            out = self.adopt()
        self.assertEqual(self.copied(), [])
        self.assertIn("can tell", out["not_copied"])

    def test_c3_returning_to_an_edition_that_cannot_tell_the_one_in_use_does(self):
        self.connected(self.other())
        self.adopt()
        for copy in self.copied():
            copy.unlink()
        out = components.drop("cortex")["cortex"]
        self.assertEqual(len(self.copied()), 1)
        self.assertNotIn("not_copied", out)


class Corrections(New):
    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")

    def test_c4_the_old_note_becomes_the_history_of_the_new_one(self):
        (old,) = self.notes("The fig is ripe.", kind="fact")
        done = mem.change([{"text": "The fig is dry.", "source": "t"}], old, 1, "It dried")
        self.assertIn("history", done["proposals"][0]["old_text"])
        out = must(done)
        new = out["observe"][0]["record_id"]
        self.assertEqual([r["state"] for r in out["retire"]], ["replaced"])
        self.assertEqual(
            self.said(new), [("replaced", "The fig is ripe."), ("current", "The fig is dry.")]
        )
        self.assertNotIn("ripe", json.dumps(start.start()))
        self.assertEqual(ct.records(ct.configuration(), [new])[0][0]["kind"], "fact")

    def test_c4_the_proposal_says_before_the_yes_what_cortex_does_not_keep(self):
        one, two = self.notes("The fig is ripe.", "The kettle is red.")
        new = [{"text": "Both.", "source": "t"}]
        for also in ((), [(two, 1)]):
            with self.subTest(also=also):
                mem.change(new, one, 1, "Together", also)
                asked = proposals.pending()["proposals"][-1]
                self.assertIn("concluded from it is withdrawn", asked["old_text"])
                self.assertEqual("came from another" in asked["old_text"], bool(also))

    def test_c4_what_goes_in_cascade_does_not_come_back_after_a_correction(self):
        (old,) = self.notes("The fig is ripe.")
        derived = chain(self, old)
        must(mem.change([{"text": "The fig is dry.", "source": "t"}], old, 1, "It dried"))
        refused_again(self, derived)
        # What the source said stays as its history, and can be said again.
        self.assertTrue(
            yes(mem.remember([{"text": "The fig is ripe.", "source": "u"}]))["verified"]
        )

    def test_c4_what_goes_in_cascade_does_not_come_back_after_a_withdrawal(self):
        (old,) = self.notes("The fig is ripe.")
        derived = chain(self, old)
        must(mem.change([], old, 1, "wrong"))
        refused_again(self, derived)

    def test_c4_nor_what_an_earlier_version_of_a_conclusion_said(self):
        (old,) = self.notes("The fig is ripe.")
        jar, lid = chain(self, old)
        must(mem.change([{"text": "The jar is empty.", "source": "t"}], jar, 1, "Used"))
        must(mem.change([], old, 1, "wrong"))
        out = yes(mem.remember([{"text": "The jar is full.", "source": "u"}]))
        self.assertFalse(out["verified"], out)

    def test_c4_an_old_version_is_not_called_withdrawn(self):
        (old,) = self.notes("The fig is ripe.")
        new = must(mem.change([{"text": "The fig is dry.", "source": "t"}], old, 1, "It dried"))
        with patch("sys.argv", ["savia", "memory", "read", old]):
            out = io.TextIOWrapper(io.BytesIO())
            with patch("sys.stdout", out):
                self.assertEqual(cli.main(), 0)
        said = json.loads(out.buffer.getvalue())
        self.assertEqual(said["state"], "replaced")
        self.assertEqual(said["now"], new["observe"][0]["record_id"])

    def test_c4_what_was_corrected_can_be_said_again(self):
        (old,) = self.notes("The fig is ripe.")
        must(mem.change([{"text": "The fig is dry.", "source": "t"}], old, 1, "It dried"))
        self.assertTrue(
            yes(mem.remember([{"text": "The fig is ripe.", "source": "u"}]))["verified"]
        )

    def test_c4_twenty_notes_become_one_and_the_proposal_shows_them_whole(self):
        texts = [f"Shelf {n} holds " + "jars and " * 40 + f"box {n}." for n in range(20)]
        ids = [i for n in range(0, 20, 10) for i in self.notes(*texts[n : n + 10])]
        new = [{"text": "Every shelf holds jars.", "source": "t"}]
        done = mem.change(new, ids[0], 1, "Together", [(i, 1) for i in ids[1:]])
        (asked,) = done["proposals"]
        for text in texts:
            self.assertIn(text, asked["replaces"]["text"])
        self.assertEqual([r["id"] for r in asked["replaces"]["also"]], ids[1:])
        ((rec,), _) = proposals.stored()
        body = f"{asked['replaces']['text']}\n→\n{asked['text']}"
        self.assertIsNone(self.ask(rec, body))
        self.assertIsNotNone(self.ask(rec, body.replace("box 7", "box 8")))
        self.assertEqual(proposals.pending()["proposals"][0]["digest"], asked["digest"])
        out = must(done)
        self.assertEqual([r["record_id"] for r in out["retire"]], ids)
        said = self.said(out["observe"][0]["record_id"])
        self.assertEqual({t for s, t in said if s == "replaced"}, set(texts))
        (asked,) = mem.change([], out["observe"][0]["record_id"], 1, "wrong")["proposals"]
        self.assertEqual(asked["earlier_versions_erased"], 20)

    def test_c4_the_limits_of_what_one_note_replaces(self):
        ids = self.notes("The fig is ripe.", "The kettle is red.")
        new = [{"text": "Both.", "source": "t"}]
        wrong = (
            [(f"{ids[1]}{n}", 1) for n in range(20)],
            [(ids[0], 1)],
            [(ids[1], 2)],
            [(ids[1], True)],
        )
        for also in wrong:
            with self.subTest(also=also[:2]):
                self.assertRaises(Stop, mem.change, new, ids[0], 1, "Together", also)
        self.assertRaises(Stop, mem.change, [], ids[0], 1, "Together", [(ids[1], 1)])
        self.assertEqual(proposals.stored()[0], [])

    def test_c4_notes_of_two_projects_are_not_joined_without_saying_whose_it_is(self):
        with self.project("garden"):
            (one,) = self.notes("The fig is ripe.")
        with self.project("kitchen"):
            (two,) = self.notes("The kettle is red.")
            also = [(two, 1)]
            with self.assertRaisesRegex(Stop, "different projects"):
                mem.change([{"text": "Both.", "source": "t"}], one, 1, "Together", also)
            done = mem.change([{"text": "[shared] Both.", "source": "t"}], one, 1, "All", also)
            row = self.record(must(done))
        self.assertEqual((row["text"], row.get("project")), ("Both.", None))

    def test_c4_all_or_none_if_one_changed_meanwhile(self):
        ids = self.notes("The fig is ripe.", "The kettle is red.", "The pan is hot.")
        new = [{"text": "Three things.", "source": "t"}]
        done = mem.change(new, ids[0], 1, "Together", [(i, 1) for i in ids[1:]])
        ct.invoke(ct.configuration(), "batch", contracts.batch([], [(ids[2], 1)]))
        out = yes(done)
        self.assertFalse(out["verified"])
        rows = ct.records(ct.configuration(), ids)[0]
        self.assertEqual([bool(r["text"]) for r in rows], [True, True, False])
        self.assertIn("refused", proposals.stored()[0][0])

    def test_c4_an_answer_that_was_lost_is_recovered_without_repeating_it(self):
        ids = self.notes("The fig is ripe.", "The kettle is red.")
        done = mem.change([{"text": "Both.", "source": "t"}], ids[0], 1, "All", [(ids[1], 1)])
        real = ct.invoke

        def lost(cfg, op, args):
            out = real(cfg, op, args)
            if op == "batch":
                raise Stop("Cortex · UNAVAILABLE")
            return out

        with patch("s2.transport.invoke", side_effect=lost):
            self.assertFalse(yes(done)["verified"])
        self.assertEqual(mem.flush()["delivered"], 1)
        self.assertEqual(len(mem.search("Both")["references"]), 1)

    def test_c4_a_withdrawal_erases_the_earlier_versions_it_said(self):
        (one,) = self.notes("The fig is ripe.")
        for text in ("The fig is dry.", "The fig is gone."):
            done = must(mem.change([{"text": text, "source": "t"}], one, 1, "New"))
            one = done["observe"][0]["record_id"]
        done = mem.change([], one, 1, "wrong")
        self.assertEqual(done["proposals"][0]["earlier_versions_erased"], 2)
        must(done)
        self.assertEqual(mem.view(one, history=True)["versions"], [])
        self.assertFalse(
            yes(mem.remember([{"text": "The fig is dry.", "source": "u"}]))["verified"]
        )

    def corrected(self, ident, *texts):
        """The identifier of the last of several corrections, one after another."""
        for text in texts:
            done = must(mem.change([{"text": text, "source": "t"}], ident, 1, "New"))
            ident = done["observe"][0]["record_id"]
        return ident

    def test_c4_what_an_earlier_version_said_does_not_come_back_under_other_labels(self):
        """Cortex marks each text word for word, with its labels: the phrase has to be known."""
        with self.project("garden"), self.project("kitchen"):
            for n, typed in enumerate(self.TYPED):
                with self.subTest(typed=typed):
                    phrase = f"The key number {n} is blue"
                    (old,) = self.outside({"text": typed + phrase})
                    last = self.corrected(old, f"Key {n} is red.", f"Key {n} is lost.")
                    self.withdraw(last)
                    self.stopped(phrase)
                    self.stopped(phrase.upper().replace(" ", "  "), "lesson")
                    self.stopped(f"Key {n} is red.")
                    self.stopped(f"Key {n} is lost.")

    def test_c4_nor_what_was_saved_in_a_project_since_removed(self):
        with self.project("cellar"):
            (old,) = self.outside({"text": "[project:cellar] [fact] The safe is behind the clock"})
            self.withdraw(self.corrected(old, "The safe is gone."))
        projects.remove("cellar")
        with self.project("kitchen"):
            self.stopped("The safe is behind the clock")

    def test_c4_nor_when_the_answer_of_the_withdrawal_was_lost(self):
        with self.project("garden"), self.project("kitchen"):
            (old,) = self.outside({"text": self.TYPED[2] + "The key is blue"})
            last = self.corrected(old, "The key is red.")
            real = ct.invoke

            def lost(cfg, op, args):
                out = real(cfg, op, args)
                if op == "batch":
                    raise Stop("Cortex · UNAVAILABLE")
                return out

            with patch("s2.transport.invoke", side_effect=lost):
                self.assertTrue(yes(mem.change([], last, 1, "wrong"))["queued"])
            mem.flush()
            self.stopped("The key is blue")

    def test_c4_nor_what_a_correction_erased_instead_of_keeping_it(self):
        """Cortex does so with a note that came from another of those that are replaced."""
        with self.project("garden"), self.project("kitchen"):
            one, two = self.outside(
                {"text": self.TYPED[2] + "The key is blue"}, {"text": self.TYPED[2] + "Jam is red"}
            )
            two = self.corrected(two, self.TYPED[1] + "Jam is dark")
            new = [{"text": "[shared] Blue key, dark jam.", "source": "t"}]
            done = mem.change(new, one, 1, "Together", [(two, 1)])
            real = ct.standing

            def erased(cfg, idents):
                rows = real(cfg, idents)
                return [{**r, "status": "withdrawn"} if r["record_id"] == two else r for r in rows]

            with patch("s2.transport.standing", side_effect=erased):
                self.assertIn("erased", " ".join(must(done)["warnings"]))
            self.stopped("Jam is dark")
            self.stopped("Jam is red")
            # What was kept is history, and can be said again.
            self.assertTrue(self.save("The key is blue")["verified"])

    def test_c4_a_withdrawal_that_would_erase_more_than_it_said_is_refused(self):
        (one,) = self.notes("The fig is ripe.")
        new = must(mem.change([{"text": "The fig is dry.", "source": "t"}], one, 1, "New"))
        ident = new["observe"][0]["record_id"]
        with patch("s2.transport.standing", return_value=[{"earlier_versions": 0}]):
            done = mem.change([], ident, 1, "wrong")
        self.assertIn("blocked", proposals.pending()["proposals"][0])
        self.assertFalse(yes(done)["verified"])
        self.assertTrue(ct.records(ct.configuration(), [ident])[0][0]["text"])

    def test_c4_a_text_said_to_be_kept_is_never_erased(self):
        (old,) = self.notes("The fig is ripe.")
        done = mem.change([{"text": "The fig is dry.", "source": "t"}], old, 1, "It dried")
        components.update_state(lambda d: d["in_use"]["cortex"].update(history=False))
        self.assertFalse(yes(done)["verified"])
        self.assertEqual(ct.records(ct.configuration(), [old])[0][0]["text"], "The fig is ripe.")

    def test_c4_by_the_command_line(self):
        ids = self.notes("The fig is ripe.", "The kettle is red.")
        args = ["memory", "correct", ids[0], "--version", "1", "--also", f"{ids[1]}=1"]
        args += ["--reason", "Together", "--source", "t"]
        (asked,) = self.cli(*args, raw=b"Both.")["proposals"]
        out = self.cli("memory", "approve", asked["id"], "--digest", asked["digest"])
        self.assertEqual(len(out["approved"][0]["retire"]), 2)
        bad = [*args[:-5], ids[1], *args[-4:]]
        self.cli(*bad, raw=b"Both.", rc=2)

    def test_c4_a_copy_of_the_own_space_holds_the_history(self):
        (old,) = self.notes("The fig is ripe.")
        new = must(mem.change([{"text": "The fig is dry.", "source": "t"}], old, 1, "It dried"))
        mem.backup()
        mem.restore()
        said = self.said(new["observe"][0]["record_id"])
        self.assertEqual(said[0], ("replaced", "The fig is ripe."))


ADAPTER = (ROOT / "tools/local-read.mjs").read_text()
# What the adapter takes from inside an edition, beyond the public door of its store. Read from the
# adapter itself: what it starts to use later is altered here too.
INSIDE = sorted(
    {m[1] for m in re.finditer(r"\b(?:claims|history|marks)\??\.(\w+)", ADAPTER) if m[1] != "ts"}
    | set(re.findall(r"\bstore\.(\w+)", ADAPTER)) - {"execute", "close", "db"}
)


@needs_node
@needs_history
class Cascade(New):
    """An edition that changes inside is not adopted as if it still told what leaves with a note."""

    def altered(self, label, change):
        copy = self.root / label
        shutil.copytree(self.edition, copy, ignore=shutil.ignore_patterns("node_modules"))
        change(copy / "src")
        return copy

    def renamed(self, old, new, modules=False):
        """The same edition with one of its names changed wherever it is said."""

        def change(src):
            for path in src.glob("*.ts"):
                code = path.read_text()
                if modules:
                    code = code.replace(f"/{old}.ts", f"/{new}.ts")
                else:
                    code = re.sub(rf"\b{old}\b", new, code)
                path.write_text(code)
            if modules:
                (src / f"{old}.ts").rename(src / f"{new}.ts")

        return self.altered(f"{old}-{new}", change)

    def tells(self, repo):
        """Whether all that a withdrawal would erase with a note is still said, asked apart from
        the rehearsal: a conclusion, what it said before, and a conclusion from that one.
        """
        base = self.root / f"base-{repo.name}"
        base.mkdir(mode=0o700)
        cfg = ct.synthetic(base, str(repo))
        (base / "scope.json").write_bytes(encode(THEIRS))
        ct.invoke(cfg, "init", {})

        def note(text, **more):
            body = {"schema_version": 1, "observe": [observed(text, text, **more)], "retire": []}
            return ct.invoke(cfg, "batch", body)[0]["observe"][0]["record_id"]

        source, old = note("The fig is ripe."), note("The jar was full.")
        jar = note("The jar is full.", replaces=[{"record_id": old, "expected_version": 1}])
        lid = note("The lid is shut.")
        cmd = [*ct.node(), "--input-type=module", "-e", CONCLUDE, str(repo / "src")]
        support = [source, jar, lid]
        done = subprocess.run(
            [*cmd, *ct.paths(cfg), *support],
            env=ct.environment(cfg),
            capture_output=True,
            timeout=600,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        said = sorted(ct.concluded(cfg, [source]))
        self.assertEqual(said, ["The jar is full.", "The jar was full.", "The lid is shut."])

    def refused(self, repo):
        with self.assertRaises(Stop):
            contracts.cortex(str(repo))

    def test_c9_the_edition_as_it_is_is_adopted_and_tells(self):
        self.assertFalse(contracts.cortex(str(self.edition))["mcp"])
        self.tells(self.edition)

    def test_c9_without_the_module_of_claims_it_is_not_adopted(self):
        self.refused(self.renamed("claims", "conclusions", modules=True))

    def test_c9_without_the_module_of_history_it_is_not_adopted(self):
        self.refused(self.renamed("history", "past", modules=True))

    def test_c9_when_a_conclusion_cannot_be_made_to_check_it_is_not_adopted(self):
        self.refused(self.renamed("claim_add", "claim_new"))

    def test_c9_whatever_changes_inside_it_is_refused_or_it_still_tells(self):
        self.assertIn("descendants", INSIDE)
        self.assertIn("withdrawnBefore", INSIDE)
        for name in INSIDE:
            with self.subTest(name=name):
                repo = self.renamed(name, name + "Moved")
                try:
                    found = contracts.cortex(str(repo))
                except Stop:
                    continue
                # Read through its server, the proposal says that it cannot tell.
                if not found["mcp"]:
                    self.tells(repo)
                    asked = {"queries": [], "limit": 1, "withdrawn": ["The fig is ripe."]}
                    cfg = ct.synthetic(self.root / f"base-{repo.name}", str(repo))
                    self.assertEqual(ct.invoke(cfg, "recall", asked)[0]["withdrawn"], [False])

    def test_c9_without_the_module_the_adapter_does_not_answer_that_nothing_was_concluded(self):
        copy = self.renamed("claims", "conclusions", modules=True)
        base = self.root / "base"
        base.mkdir(mode=0o700)
        cfg = ct.synthetic(base, str(copy))
        (base / "scope.json").write_bytes(encode(THEIRS))
        ct.invoke(cfg, "init", {})
        notes = [observed("The fig is ripe.", "a"), observed("The jar is full.", "b")]
        rows = ct.invoke(cfg, "batch", {"schema_version": 1, "observe": notes, "retire": []})[0]
        ids = [r["record_id"] for r in rows["observe"]]
        self.assertEqual(ct.concluded(cfg, ids[:1]), [])
        cmd = [*ct.node(), "--input-type=module", "-e", CONCLUDE, str(copy / "src")]
        subprocess.run([*cmd, *ct.paths(cfg), *ids], env=ct.environment(cfg), check=True)
        with self.assertRaises(Stop):
            ct.concluded(cfg, ids[:1])


class Saying(New):
    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")

    def test_c4_a_withdrawal_says_that_what_was_concluded_goes_too(self):
        (ident,) = self.notes("The fig is ripe.")
        (asked,) = mem.change([], ident, 1, "wrong")["proposals"]
        self.assertIn("concluded from it", asked["old_text"])


@contextlib.contextmanager
def over_limit(after=0):
    """The memory is over the limit of one reading, once it has been read whole `after` times."""
    real, asked = ct.run, []

    def run(cfg, cmd, *args, **more):
        if "export" in cmd:
            asked.append(cmd)
            if len(asked) > after:
                raise Stop("Cortex · LIMIT_EXCEEDED")
        return real(cfg, cmd, *args, **more)

    with patch("s2.transport.run", side_effect=run):
        yield


class Noted(New):
    """What the reading of the memory before and after does not note, and Savia2 still does."""

    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")
        (self.old,) = self.notes("The fig is ripe.")

    def used(self, **how):
        components.update_state(lambda d: d["in_use"].update(cortex={**self.entry, **how}))

    @contextlib.contextmanager
    def server(self):
        """An edition read through its server. The copy has no packages for one: the adapter and
        the commands of Cortex answer for it.
        """
        self.used(mcp=True, read=False, history=False)

        def answered(cfg, op, args):
            return ct.invoke({**cfg, "mcp": False}, op, args)

        with patch("s2.transport.through_mcp", side_effect=answered):
            yield

    def withdraw(self):
        return must(mem.change([], self.old, 1, "wrong"))

    def over_the_limit(self, new):
        derived = chain(self, self.old)
        with over_limit():
            done = must(mem.change(new, self.old, 1, "wrong"))
        self.assertNotIn(mem.UNSEEN, done["warnings"])
        refused_again(self, derived)

    def test_c5_over_the_limit_of_one_reading_a_withdrawal_asks_the_edition(self):
        self.over_the_limit([])

    def test_c5_over_the_limit_of_one_reading_a_correction_asks_the_edition(self):
        self.over_the_limit([{"text": "The fig is dry.", "source": "t"}])

    def test_c5_also_when_the_correction_itself_takes_it_over_the_limit(self):
        derived = chain(self, self.old)
        with over_limit(after=1):
            done = must(
                mem.change([{"text": "The fig is dry.", "source": "t"}], self.old, 1, "New")
            )
        self.assertNotIn(mem.UNSEEN, done["warnings"])
        refused_again(self, derived)

    def test_c5_over_the_limit_it_holds_when_the_answer_was_lost(self):
        derived = chain(self, self.old)
        real = ct.invoke

        def lost(cfg, op, args):
            out = real(cfg, op, args)
            if op == "batch":
                raise Stop("Cortex · UNAVAILABLE")
            return out

        with over_limit():
            with patch("s2.transport.invoke", side_effect=lost):
                self.assertTrue(yes(mem.change([], self.old, 1, "wrong"))["queued"])
            mem.flush()
        refused_again(self, derived)

    def test_c5_an_earlier_version_is_noted_when_the_reading_leaves_history_out(self):
        jar, _ = chain(self, self.old)
        must(mem.change([{"text": "The jar is empty.", "source": "t"}], jar, 1, "Used"))
        # An edition that keeps history, rehearsed before Savia2 asked for it.
        self.used(history=False)
        self.withdraw()
        out = yes(mem.remember([{"text": "The jar is full.", "source": "u"}]))
        self.assertFalse(out["verified"], out)

    def test_c4_an_edition_read_by_its_server_notes_it_and_does_not_say_otherwise(self):
        derived = chain(self, self.old)
        with self.server():
            asked = mem.change([], self.old, 1, "wrong")
            said = asked["proposals"][0]["old_text"]
            self.assertIn("concluded from it is erased", said)
            self.assertNotIn("cannot tell", said)
            done = must(asked)
            self.assertNotIn(mem.UNSEEN, done["warnings"])
            refused_again(self, derived)

    def test_c4_when_nothing_can_tell_what_was_concluded_it_is_said(self):
        chain(self, self.old)
        with self.server(), over_limit():
            self.assertIn(mem.UNSEEN, self.withdraw()["warnings"])

    def test_c5_an_edition_that_stops_answering_does_not_block_a_withdrawal(self):
        derived = chain(self, self.old)
        with patch("s2.transport.concluded", side_effect=Stop("Cortex · UNAVAILABLE")):
            self.assertNotIn(mem.UNSEEN, self.withdraw()["warnings"])
            refused_again(self, derived)
            (other,) = self.notes("The pear is ripe.")
            with over_limit():
                done = must(mem.change([], other, 1, "wrong"))
            self.assertIn(mem.UNSEEN, done["warnings"])


if __name__ == "__main__":
    unittest.main()
