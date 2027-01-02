"""Context, variants, bound criteria and constraints together, through the public commands.

Every person, note and date is invented. One choice uses all of them at once. Then each note in turn
is withdrawn and every way out that tells of notes or tasks is walked: none may say its words.
"""

import io
import subprocess
import sys
import tarfile
import unittest

import test_upgrade
from test_memory import needs_node
from test_savia import HANG, Fresh, must

from s2 import jobs as j
from s2 import kept, setup, variants
from s2 import memory as mem
from s2.base import ROOT, parse

TOOL = '#!/bin/sh\necho "chosen $*"\n'
SCOPE = ["--scope", "origin=north", "--scope", "format=v1"]
GOAL = "Choose one lamp offer, zebrapreference in mind"
DRAFT = "The first offer.\n"
METHOD = "meeting-agreements"
# The words of each note, and what else may be made from them.
MARKS = {
    "preference": ("zebrapreference",),
    "fact": ("zebrafact",),
    "constraint": ("zebraimpediment",),
    "variant": ("zebraevidence", "zebrasetting", "Zebrainvalid"),
}


class Together:
    """The same promises for each kind of memory. Subclasses choose it."""

    def setUp(self):
        super().setUp()
        self.choose()
        self.dest.write_text(DRAFT)
        script = self.root / "sorter"
        script.write_text(TOOL)
        kept.keep("sorter", script, "Sort lamp offers", sample=["a"])
        self.ids = {
            "preference": self.note("Lamps work offline, zebrapreference", "preference"),
            "fact": self.note("The lamp offer lasts a week, zebrafact", "fact"),
            "variant": self.variant(),
        }

    def note(self, text, kind="fact"):
        done = must(mem.remember([{"text": text, "source": "test", "kind": kind}]))
        return done["observe"][0]["record_id"]

    def variant(self):
        out = variants.propose(
            "sort-lamps",
            {"origin": "north", "format": "v1"},
            "sorter",
            {"tag": "zebrasetting"},
            ["ev:zebraevidence"],
            "Zebrainvalid changes.",
            "test",
        )
        return must(out)["observe"][0]["record_id"]

    def constrain(self):
        ident = self.note("[constraint:p-b] No evening calls, zebraimpediment")
        self.ids["constraint"] = ident
        return ident

    def said(self, *args, raw=b""):
        """One public command: everything it says, whatever its result."""
        done = subprocess.run(
            [str(ROOT / "savia"), *args], capture_output=True, timeout=HANG, input=raw
        )
        self.assertNotIn(b"Traceback", done.stderr, args)
        return (done.stdout + done.stderr).decode("utf-8", "replace")

    def answer(self, *args):
        return parse(self.said(*args).encode())

    def task(self):
        """A task that rests on a criterion, a source, a variant and someone it affects."""
        self.said("memory", "recall", "lamps offline")
        args = ["task", "create", METHOD, GOAL, "--criterion", "One offer", "--because", "x"]
        args += ["--source", self.ids["fact"], "--variant", self.ids["variant"], *SCOPE]
        args += ["--affects", "p-b"]
        preview = self.answer(*args)
        (ref,) = [r["ref"] for r in preview["would_bind"] if "zebrapreference" in r["text"]]
        return self.answer(*args, "--decided-by", ref)["id"]

    def reviewed(self):
        ident = self.task()
        self.answer("task", "delegate", ident)
        digest = self.answer("task", "deliver", ident, str(self.dest))["sha256"]
        out = self.answer(
            "task", "review", ident, "--sha", digest, "--by", "other", "--proof", "c1=Line 1."
        )
        return ident, digest, out

    def withdraw(self, ident):
        """The person asks for it and says yes."""
        asked = self.answer("memory", "withdraw", ident, "--version", "1", "--reason", "Gone")
        (row,) = asked["proposals"]
        done = self.answer("memory", "approve", row["id"], "--digest", row["digest"])
        self.assertTrue(done["verified"])

    def story(self):
        """A lesson saved, another waiting, a task held back and one ready."""
        _, _, first = self.reviewed()
        (row,) = first["learned"]["proposals"]
        saved = self.answer("memory", "approve", row["id"], "--digest", row["digest"])
        self.lesson = saved["approved"][0]["observe"][0]["record_id"]
        self.waiting = self.reviewed()[0]
        held = self.task()
        self.answer("task", "delegate", held)
        self.held = (held, self.answer("task", "deliver", held, str(self.dest))["sha256"])
        self.constrain()
        self.ready = self.task()

    def outputs(self):
        held, digest = self.held
        words = "lamp offer offline calls evening week"
        every = {
            "start": ("start",),
            "how": ("how", words, "--said", words),
            "how with its scope": ("how", "sort lamps", *SCOPE),
            "variant run": ("variant", "run", "sort-lamps", *SCOPE, "--", "x"),
            "recall of words": ("memory", "recall", words),
            "recall": ("memory", "recall"),
            "recall of lessons": ("memory", "recall", "[lesson]"),
            "read of the lesson": ("memory", "read", self.lesson),
            "history of the lesson": ("memory", "read", self.lesson, "--history"),
            "pending": ("memory", "pending"),
            "maintenance": ("memory", "maintenance"),
            "method": ("cap", "show", METHOD),
            "open tasks": ("task", "open"),
            "new task": ("task", "create", METHOD, "Choose a lamp", "--criterion", "One"),
        }
        for kind, ident in self.ids.items():
            every[f"read of the {kind}"] = ("memory", "read", ident)
            every[f"impact of the {kind}"] = ("memory", "impact", ident)
        for name, ident in (("ready", self.ready), ("held", held), ("reviewed", self.waiting)):
            every[f"show of the {name} task"] = ("task", "show", ident)
        every["delegate"] = ("task", "delegate", self.ready)
        every["deliver"] = ("task", "deliver", held, str(self.dest))
        every["review"] = (
            *("task", "review", held, "--sha", digest, "--by", "other", "--proof", "c1=L1."),
        )
        return {where: self.said(*args) for where, args in every.items()}

    def withdrawn(self, kind):
        self.story()
        before = "".join(self.outputs().values())
        for mark in MARKS[kind]:
            # Otherwise its absence afterwards would say nothing.
            self.assertIn(mark, before, mark)
        self.withdraw(self.ids[kind])
        self.assertIn("withdrawn", self.said("memory", "read", self.ids[kind]))
        for where, out in self.outputs().items():
            for mark in MARKS[kind]:
                # The goal names the preference: no way out may repeat it either.
                self.assertNotIn(mark, out, where)

    def test_a_variant_is_never_a_criterion(self):
        """It says which tool serves a scope. It would also take one of the three references."""
        self.said("memory", "recall")
        self.assertIn("zebraevidence", self.said("memory", "read", self.ids["variant"]))
        args = ["task", "create", METHOD, "Choose a lamp", "--criterion", "One", "--because", "x"]
        offered = [row["text"] for row in self.answer(*args)["would_bind"]]
        self.assertEqual(offered, ["Lamps work offline, zebrapreference"])
        # Nor when it is given as a source: it stays one, and is not bound as a criterion.
        made = self.answer(*args, "--source", self.ids["variant"], "--decided-by", "none")
        shown = self.answer("task", "show", made["id"])
        self.assertEqual([s["id"] for s in shown["sources"]], [self.ids["variant"]])
        self.assertEqual(shown.get("bound", []), [])
        # Nor is its withdrawal told as that of a criterion that was read.
        self.said("memory", "recall")
        self.withdraw(self.ids["variant"])
        self.assertNotIn("changed_since_read", self.answer(*args))

    def test_a_withdrawn_preference_is_said_nowhere(self):
        self.withdrawn("preference")

    def test_a_withdrawn_source_is_said_nowhere(self):
        self.withdrawn("fact")

    def test_a_withdrawn_constraint_is_said_nowhere(self):
        self.withdrawn("constraint")

    def test_a_withdrawn_variant_is_said_nowhere(self):
        self.withdrawn("variant")

    def test_one_choice_uses_all_of_them(self):
        ident, _, out = self.reviewed()
        self.assertEqual(out["learned"]["proposals"][0]["source"].split("+")[0], "savia2:" + ident)
        self.constrain()
        shown = self.answer("task", "show", ident)
        self.assertEqual((shown["state"], shown["viable"]), ("unresolved_constraint", False))
        self.assertEqual([b["id"] for b in shown["bound"]], [self.ids["preference"]])
        self.assertEqual([s["id"] for s in shown["sources"]], [self.ids["fact"]])
        self.assertEqual(shown["variant"]["id"], self.ids["variant"])
        # The criterion changes: its free text goes, and the constraint is still said.
        self.withdraw(self.ids["preference"])
        shown = self.answer("task", "show", ident)
        self.assertEqual((shown["valid"], shown["viable"]), (False, False))
        self.assertIn("ask", shown)
        self.assertNotIn("goal", shown)
        self.assertEqual(shown["constraints"][0]["reference"], self.ids["constraint"])


class Dome(Together, Fresh):
    def choose(self):
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")


@needs_node
class Cortex(Together, Fresh):
    def choose(self):
        setup.answer("memory", "own")


@needs_node
class SavedByMain(Fresh):
    """A task that the code of origin/main saved opens with this one and loses nothing."""

    def test_it_opens_as_it_was(self):
        why = test_upgrade.unavailable()
        if why:
            self.skipTest(why)
        older = self.root / "older"
        older.mkdir()
        packed = test_upgrade.git("archive", "--format=tar", test_upgrade.BASE).stdout
        with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
            safe = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            tar.extractall(older, **safe)
        setup.answer("memory", "own")
        note = must(mem.remember([{"text": "Lamps work offline", "source": "test"}]))
        note = note["observe"][0]["record_id"]

        def main(*args):
            done = subprocess.run(
                [sys.executable, "-B", str(older / "savia"), *args],
                capture_output=True,
                timeout=HANG,
            )
            self.assertEqual(done.returncode, 0, done.stderr[-300:])
            return parse(done.stdout)

        made = main(
            "task", "create", METHOD, "Choose a lamp", "--criterion", "One offer", "--source", note
        )
        before = main("task", "show", made["id"])
        now = self.cli("task", "show", made["id"])
        self.assertEqual({k: now.get(k) for k in before}, before)
        self.cli("task", "delegate", made["id"])
        self.dest.write_text(DRAFT)
        self.cli("task", "deliver", made["id"], str(self.dest))
        self.assertEqual(j.load(made["id"])["state"], "delivered")


if __name__ == "__main__":
    unittest.main()
