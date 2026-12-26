"""Memory that is not lost, projects kept apart, and a setup that resumes."""

import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from test_savia import Fresh

from s2 import brains, components, contracts, projects, setup, start
from s2 import catalog as cat
from s2 import jobs as j
from s2 import memory as mem
from s2 import transport as ct
from s2.base import ROOT, Refused, Stop, home, save

NODE = start.probe()
needs_node = unittest.skipUnless(NODE, "Node.js 22.16+ with SQLite FTS5 is needed")


class Kept(Fresh):
    """The same promises for each kind of memory. Subclasses choose it."""

    def setUp(self):
        super().setUp()
        self.choose()

    def choose(self):
        self.dome = self.root / "dome"
        (self.dome / "notes").mkdir(parents=True)
        (self.dome / "notes/supplier.md").write_text(
            "---\ntitle: S\n---\nParsley comes from Verde."
        )
        setup.answer("memory", f"dome:{self.dome}")

    def save(self, text, **kw):
        return mem.remember([{"text": text, "source": "test", **kw}])

    def texts(self, query=None):
        return [n["text"] for n in mem.recall(query)["notes"]]

    def project(self, name, memory=None):
        repo = self.root / name
        repo.mkdir(exist_ok=True)
        projects.add(name, [repo], memory)
        return patch.dict(os.environ, {"SAVIA2_PROJECT": name})

    def test_saved_and_recovered_in_another_session(self):
        self.assertTrue(self.save("We deploy on Mondays", kind="decision")["verified"])
        said = start.start()["memory"]["notes"]
        self.assertEqual(said[0]["text"], "[shared] [decision] We deploy on Mondays")
        self.assertRaises(Stop, self.save, "x", kind="gossip")
        self.assertEqual(list((home() / mem.OUTBOX).glob("*")), [])

    def test_nothing_is_lost_while_the_memory_is_away(self):
        with patch("s2.transport.invoke", side_effect=Stop("away")):
            out = self.save("Said during the outage", date="2026-12-01T10:00:00Z")
        self.assertTrue(out["queued"])
        self.assertFalse(out["verified"])
        self.assertEqual(start.start()["outbox"]["delivered"], 1)
        note = mem.recall("outage")["notes"][0]
        self.assertEqual((note["date"], note["text"][-6:]), ("2026-12-01", "outage"))
        self.assertEqual(mem.flush(), {"delivered": 0, "waiting": 0})

    def test_a_delivery_with_unknown_result_is_not_repeated(self):
        real = ct.invoke

        def cut(cfg, op, args):
            out = real(cfg, op, args)
            if op == "batch":
                raise subprocess.TimeoutExpired("batch", 1)
            return out

        with patch("s2.transport.invoke", side_effect=cut):
            self.assertTrue(self.save("Only once")["queued"])
        self.assertEqual(mem.flush()["delivered"], 1)
        self.assertEqual(sum("Only once" in t for t in self.texts("once")), 1)

    def test_a_refusal_is_kept_aside(self):
        with patch("s2.transport.invoke", side_effect=Stop("away")):
            self.save("Refused later")
        with patch("s2.transport.invoke", side_effect=Refused("no")):
            self.assertEqual(mem.flush()["refused"], "no")
        self.assertEqual(len(list((home() / mem.OUTBOX).glob("*.refused"))), 1)

    def test_correct_and_withdraw(self):
        ident = self.save("Water on Mondays")["observe"][0]["record_id"]
        new = [{"text": "[shared] Water on Tuesdays", "source": "test"}]
        mem.change(new, ident, 1, "New plan")
        self.assertEqual(mem.view(ident)["state"], "withdrawn")
        self.assertEqual(self.texts("water"), ["[shared] Water on Tuesdays"])
        self.assertRaises(Stop, mem.change, [], ident, 1, "Again")

    def test_projects_stay_apart(self):
        with self.project("alpha"):
            self.save("The budget is ten")
        with self.project("beta"):
            self.save("The budget is twenty")
            self.assertEqual(self.texts("budget"), ["[project:beta] The budget is twenty"])
            self.assertNotIn("ten", str(start.start()["memory"]["notes"]))
        self.assertEqual(len(self.texts("budget")), 2)

    def test_reviews_teach_the_next_choice(self):
        with self.project("alpha"):
            ident = self.task()
            j.delegate(ident)
            digest = j.deliver(ident, self.dest)["sha256"]
        # Reviewed from elsewhere, the lesson still goes to the memory and project of the task.
        with self.project("beta"):
            out = j.review(ident, digest, "other", ["c1=no date"], "Leaves the date out")
            self.assertEqual(out["learned"], "saved")
            past = cat.show("meeting-agreements")["experience"]
            self.assertEqual(past, ["[failed] in another project"])
        with self.project("alpha"):
            self.assertIn("Leaves the date out", cat.show("meeting-agreements")["experience"][0])

    def test_a_project_with_its_own_memory(self):
        other = self.root / "other"
        other.mkdir()
        ct.attach("client", "dome", path=str(other))
        with self.project("alpha", "client"):
            self.save("Confidential")
            ident = self.task()
        self.assertEqual(self.texts("confidential"), [])
        self.assertEqual(len(list(other.rglob("*.md"))), 1)
        self.assertTrue(j.show(ident)["valid"])
        j.delegate(ident)
        j.review(ident, j.deliver(ident, self.dest)["sha256"], "other", ["c1=no"], "No date")
        self.assertEqual(self.texts(), [])
        self.assertEqual(len(list(other.rglob("*.md"))), 2)
        self.assertRaises(Stop, brains.remove, "client")

    def test_recall_has_a_budget(self):
        for i in range(8):
            self.save(f"Parrot {i} " + "x" * 900)
        notes = mem.recall("parrot")["notes"]
        self.assertLess(sum(len(n["text"]) for n in notes), 1700)
        self.assertTrue(all(n["more"] for n in notes))


class Dome(Kept):
    def test_notes_of_the_person_are_read_and_never_changed(self):
        self.assertIn("Verde", mem.recall("parsley supplier")["notes"][0]["text"])
        ident = "notes/supplier.md"
        self.task(refs=[ident])
        with self.assertRaisesRegex(Stop, "did not write"):
            mem.change([], ident, 1, "No")
        for bad in ("../x.md", "/etc/passwd", "a/../../x.md"):
            self.assertRaises(Stop, mem.view, bad)
        (self.dome / "out.md").symlink_to(ROOT / "README.md")
        self.assertRaises(Stop, mem.view, "out.md")

    def test_missing_dome_reopens_the_setup(self):
        self.assertNotEqual(setup.progress()["next"]["step"], "memory")
        self.dome.rename(self.root / "moved")
        step = setup.progress()["next"]
        self.assertEqual((step["step"], step["problem"]), ("memory", "The dome folder is missing."))
        self.assertEqual(start.start()["memory"]["state"], "blocked")
        self.assertTrue(self.save("Meanwhile")["queued"])
        out = setup.answer("memory", f"dome:{self.root / 'moved'}")
        self.assertEqual(out["done"]["outbox"]["delivered"], 1)


@needs_node
class Cortex(Kept):
    def choose(self):
        setup.answer("memory", "own")

    def test_an_engine_that_breaks_the_contract_never_touches_the_data(self):
        self.save("Before")
        repo = self.root / "engine"
        shutil.copytree(ct.ENGINE, repo)
        self.assertEqual(components.use("cortex", repo=repo)["cortex"]["source"], "path")
        self.assertEqual(len(list((home() / "backups").rglob("*.json"))), 1)
        store = repo / "src/store.ts"
        store.write_text(store.read_text().replace("withdrawn_at", "gone_at"))
        components.set_policy("follow")
        self.assertRaises(Stop, contracts.cortex, repo)
        self.assertTrue(self.save("During")["queued"])
        shutil.copy(ct.ENGINE / "src/store.ts", store)
        self.assertEqual(mem.flush()["delivered"], 1)
        components.drop("cortex")
        self.assertEqual(len(self.texts()), 2)

    def test_connection_made_with_02(self):
        self.save("From before")
        d = home() / "cortex"
        (home() / "memory.json").unlink()
        cfg = {"local": False, "dir": str(d), "scope_file": str(d / "scope.json"), "mcp": False}
        cfg.update(database=str(d / "cortex.sqlite"), keys=str(d / "state"), read_only=False)
        cfg.update(scope=ct.sha((d / "scope.json").read_bytes()), repo=str(ct.ENGINE), engine="x")
        save(home() / "cortex.json", cfg)
        self.assertEqual(len(self.texts()), 1)


class Setup(Fresh):
    def test_what_is_said_before_choosing_waits(self):
        out = mem.remember([{"text": "Early", "source": "test"}])
        self.assertIn("setup", out["reason"])
        folder = self.root / "dome"
        folder.mkdir()
        done = setup.answer("memory", f"dome:{folder}")["done"]
        self.assertEqual(done["outbox"], {"delivered": 1, "waiting": 0})

    def test_resumes_at_the_step_that_is_missing(self):
        self.assertEqual(setup.progress()["steps_left"], 3)
        self.assertEqual(setup.pending()[1]["options"][0]["value"], "review")
        for step, value in [
            ("memory", "dome:"),
            ("memory", "x"),
            ("evolution", "x"),
            ("project", "a"),
        ]:
            self.assertRaises(Stop, setup.answer, step, value)
        self.assertEqual(setup.progress()["steps_left"], 3)
        self.assertEqual(setup.answer("evolution", "offline")["next"]["step"], "memory")
        (self.root / "d").mkdir()
        self.assertEqual(setup.answer("memory", f"dome:{self.root}/d")["next"]["step"], "project")
        self.assertTrue(setup.answer("project", "none")["complete"])
        self.assertNotIn("setup", start.start())

    def test_failed_download_stays_pending_with_its_reason(self):
        with patch("s2.components.git", return_value=None):
            out = setup.answer("evolution", "follow")
        self.assertIn("did not answer", out["done"]["failed"][0])
        step = next(s for s in setup.pending() if s["step"] == "evolution")
        self.assertIn("did not answer", step["problem"])

    def test_finds_memories_already_here(self):
        dome = self.root / "savia/vaults/mine"
        dome.mkdir(parents=True)
        listed = {"domes": {"mine": {"path": "vaults/mine", "confidentiality": "N2"}}}
        (self.root / "savia/savia-vaults.domes.json").write_text(json.dumps(listed))
        values = [o["value"] for o in setup.pending()[0]["options"]]
        self.assertEqual(values[0], f"dome:{dome.resolve()}")

    def test_interview_at_a_terminal(self):
        (self.root / "d").mkdir()
        (self.root / "r").mkdir()
        typed = ["9", "3", f"dome:{self.root}/d", "3", f"shop={self.root}/r"]
        with patch("builtins.input", side_effect=typed), patch("sys.stderr"):
            self.assertTrue(setup.interview()["complete"])
        self.assertIn("shop", projects.table())

    def test_the_hook_never_stops_the_client(self):
        out = subprocess.run(
            [str(ROOT / "savia"), "start", "--hook"],
            input=b'{"source":"compact"}',
            capture_output=True,
        )
        self.assertEqual(out.returncode, 0)
        self.assertIn(b"just compacted", out.stdout)
        self.assertIn(b'"setup"', out.stdout)
        home().mkdir(mode=0o755, exist_ok=True)
        home().chmod(0o755)
        out = subprocess.run(
            [str(ROOT / "savia"), "start", "--hook"], capture_output=True, input=b""
        )
        self.assertEqual(out.returncode, 0)
        self.assertIn(b"savia doctor", out.stdout)


class Projects(Fresh):
    def test_several_repositories(self):
        for d in ("web/admin", "api"):
            (self.root / d).mkdir(parents=True)
        projects.add("shop", [self.root / "web", self.root / "api"])
        projects.add("admin", [self.root / "web/admin"])
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        for folder, expected in [
            ("web", "shop"),
            ("web/admin", "admin"),
            ("api", "shop"),
            (".", None),
        ]:
            os.chdir(self.root / folder)
            self.assertEqual(projects.active(), expected)
        os.chdir(here)
        self.assertRaises(Stop, projects.add, "own", [ROOT])
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "unknown"}):
            self.assertRaises(Stop, projects.active)

    def test_open_gives_access_to_every_repository(self):
        for d in ("web", "api"):
            (self.root / d).mkdir()
        projects.add("shop", [self.root / "web", self.root / "api"])
        env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
        self.addCleanup(os.chdir, os.getcwd())
        with (
            patch.dict(os.environ, env, clear=True),
            patch("s2.projects.shutil.which", return_value="/bin/claude"),
            patch("s2.projects.os.execv") as run,
        ):
            projects.open_client("shop", ["--resume"])
            self.assertEqual(os.environ["SAVIA2_PROJECT"], "shop")
        argv = run.call_args.args[1]
        self.assertEqual((argv.count("--add-dir"), argv[-1]), (2, "--resume"))
        self.assertEqual(Path(os.getcwd()), ROOT)


del Kept

if __name__ == "__main__":
    unittest.main()
