"""A variant is an approved note that chooses a kept tool for a declared scope, and can be undone."""

import json
import os
from unittest.mock import patch

from test_fields import EDITION, needs_fields
from test_memory import needs_node
from test_savia import Fresh, must, yes

from s2 import components, kept, projects, proposals, setup, variants, ways
from s2 import jobs as j
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Stop, home

# Prints its settings and arguments. It can fail, or say it cannot decide.
TOOL = """#!/usr/bin/env python3
import json, sys
settings = json.loads(sys.argv[1].removeprefix("--settings="))
if "boom" in sys.argv[2:] and settings.get("fragile"):
    sys.exit(1)
if "unclear" in sys.argv[2:]:
    sys.exit(3)
if "no-program" in sys.argv[2:]:
    sys.exit(127)
if "not-runnable" in sys.argv[2:]:
    sys.exit(126)
if "killed" in sys.argv[2:]:
    import os
    os.kill(os.getpid(), 9)
print(settings.get("tag", ""), *sys.argv[2:])
"""
SCOPE = {"origin": "north", "format": "v1"}


class Base(Fresh):
    def setUp(self):
        super().setUp()
        self.choose()
        self.keep()

    def choose(self):
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")

    def keep(self, script=TOOL):
        file = self.root / "script"
        file.write_text(script)
        return kept.keep("echo-tool", file, "Echo", sample=["--settings={}", "a"])

    def propose(self, tag="one", scope=SCOPE, evidence="ev:1", **more):
        given = {"tag": tag, **more.pop("settings", {})}
        return variants.propose(
            "sort-parts", scope, "echo-tool", given, [evidence], "It changes.", "test", **more
        )

    def approved(self, *args, **kw):
        return must(self.propose(*args, **kw))["observe"][0]["record_id"]

    def choice(self, scope=SCOPE):
        return ways.how("sort parts", scope=[f"{k}={v}" for k, v in scope.items()])

    def run_it(self, *args, scope=SCOPE):
        return variants.run("sort-parts", scope, list(args or ["x"]))

    def withdraw(self, ident):
        must(mem.change([], ident, 1, "No longer true"))


class Chosen(Base):
    def test_c1_pending_is_never_used_and_is_told_apart(self):
        (row,) = self.propose()["proposals"]
        out = self.choice()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{row['id']} pending", out["why"])
        self.assertEqual(self.run_it()["way"], "review")
        ident = must({"proposals": [row]})["observe"][0]["record_id"]
        out = self.run_it()
        self.assertEqual((out["way"], out["variant"], out["output"]), ("variant", ident, "one x"))

    def test_c2_one_line_says_why(self):
        chosen = self.approved()
        other = self.approved(scope={"origin": "south", "format": "v1"})
        gone = self.approved("gone", evidence="ev:2")
        self.withdraw(gone)
        out = self.choice()
        self.assertEqual((out["way"], out["variant"]), ("variant", chosen))
        self.assertNotIn("\n", out["why"])
        for part in ("in force", "format=v1 origin=north", "digest", f"{other} other scope"):
            self.assertIn(part, out["why"])
        self.keep(TOOL + "# newer\n")
        out = self.choice()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{chosen} another version of the tool", out["why"])
        self.assertIn("no rule", self.choice({"origin": "east"})["why"].lower())

    def test_c3_a_silent_memory_uses_no_variant(self):
        self.approved()
        with patch("s2.transport.invoke", side_effect=Stop("away")):
            out = self.run_it()
        self.assertEqual(out["way"], "review")
        self.assertIn("did not answer", out["why"])

    def test_c4_a_withdrawn_source_note_takes_its_variant_with_it(self):
        lesson = must(mem.remember([{"text": "North pads parts.", "source": "t"}]))
        source = lesson["observe"][0]["record_id"]
        ident = self.approved(from_note=source)
        self.assertEqual(self.choice()["variant"], ident)
        self.withdraw(source)
        out = self.choice()
        self.assertEqual(out["way"], "review")
        self.assertIn("source note", out["why"])

    def test_c4_a_withdrawn_note_takes_the_whole_chain_with_it(self):
        first = self.lesson_note("North pads parts.")
        middle = self.approved(from_note=first)
        other = {"origin": "south", "format": "v1"}
        last = self.approved(scope=other, from_note=middle)
        task = self.task(because="x", variant=last, scope=other)
        j.delegate(task)
        j.deliver(task, self.dest)
        digest = j.load(task)["delivery"]["sha256"]
        must(j.review(task, digest, "s2-reviewer", ["c1=L1 ok", "c2=L1 ok"])["learned"])
        self.assertEqual(self.choice(other)["variant"], last)
        self.withdraw(first)
        out = self.choice(other)
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{last} a note it rests on was withdrawn", out["why"])
        self.assertRaisesRegex(Stop, "rests on", self.task, because="x", variant=last, scope=other)
        self.assertIn("lost its source", json.dumps(mem.experience("meeting-agreements")))

    def test_c4_nothing_kept_here_revives_a_withdrawn_one(self):
        ident = self.approved()
        self.assertEqual(self.choice()["variant"], ident)
        self.assertTrue((home() / variants.SEEN).exists())
        self.withdraw(ident)
        self.assertIn(f"{ident} withdrawn", self.choice()["why"])

    def test_c4_a_withdrawal_approved_and_waiting_already_counts(self):
        ident = self.approved()
        with patch("s2.memory.deliver", side_effect=Stop("away")):
            self.assertFalse(yes(mem.change([], ident, 1, "No longer true"))["verified"])
        out = self.run_it()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{ident} has a withdrawal approved", out["why"])

    def waiting(self, ident, *also):
        """The person approves to replace these notes by one, and the memory does not answer."""
        with patch("s2.memory.deliver", side_effect=Stop("away")):
            note = [{"text": "Nothing to choose now.", "source": "t"}] if also else []
            done = mem.change(note, ident, 1, "wrong", also=[(i, 1) for i in also])
            self.assertFalse(yes(done)["verified"])

    def lesson_note(self, text):
        return must(mem.remember([{"text": text, "source": "t"}]))["observe"][0]["record_id"]

    def test_c4_a_tool_whose_note_waits_to_be_withdrawn_is_not_used(self):
        ident = self.approved()
        self.assertEqual(self.run_it()["variant"], ident)
        self.waiting(kept.show("echo-tool")["note"]["id"])
        out = self.run_it()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{ident} the note of its tool has a withdrawal approved", out["why"])

    def test_c3_a_mandate_declares_the_scope_of_its_variant(self):
        ident = self.approved()
        other = {"origin": "south", "format": "v2"}
        for scope, said in (
            (None, "--scope"),
            (other, "other scope"),
            ({"origin": "north"}, "other"),
        ):
            self.assertRaisesRegex(Stop, said, self.task, because="x", variant=ident, scope=scope)
        self.assertRaisesRegex(Stop, "--variant", self.task, because="x", scope=SCOPE)

    def test_c7_the_package_carries_the_variant_it_names(self):
        ident = self.approved()
        task = self.task(because="needs judgement", variant=ident, scope=SCOPE)
        held = j.delegate(task)["package"]["variant"]
        self.assertEqual((held["id"], held["scope"]), (ident, SCOPE))
        self.assertEqual(held["settings"], {"tag": "one"})
        self.assertEqual(held["digest"], kept.show("echo-tool")["digest"])

    def test_c6_a_failure_of_the_environment_rejects_nothing(self):
        ident = self.approved()
        for arg in ("no-program", "not-runnable", "killed"):
            out = self.run_it(arg)
            self.assertEqual(out["way"], "review", arg)
            self.assertIn(f"{ident} could not run just now", out["why"])
            self.assertEqual(self.run_it()["variant"], ident, arg)

    def test_c6_a_check_that_could_not_run_rejects_nothing(self):
        ident = self.approved()
        file = self.root / "check"
        file.write_text('#!/bin/sh\n[ "$1" = ok ] || exit 127\n')
        kept.keep("absent", file, "Passes only its sample", sample=["ok"])
        task = self.task(
            because="needs judgement", variant=ident, scope=SCOPE, budget=2, checks=["c1=absent"]
        )
        j.delegate(task)
        j.deliver(task, self.dest)
        self.assertEqual(self.run_it()["variant"], ident)
        j.delegate(task, change="retry")

    def test_c6_the_same_note_approved_again_is_not_tried_again(self):
        self.approved(settings={"fragile": "y"})
        self.assertEqual(self.run_it("boom")["way"], "review")
        again = must(
            variants.propose(
                "sort-parts",
                SCOPE,
                "echo-tool",
                {"tag": "one", "fragile": "y"},
                ["ev:1"],
                "It changes.",
                "another source",
            )
        )["observe"][0]["record_id"]
        out = self.run_it()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{again} rejected before (exit 1)", out["why"])

    def test_c1_a_pending_one_of_another_project_is_not_told(self):
        for label in ("alpha", "beta"):
            (self.root / label).mkdir()
            projects.add(label, [self.root / label])
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "beta"}):
            (row,) = self.propose()["proposals"]
            self.assertIn(f"{row['id']} pending", self.choice()["why"])
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
            self.assertNotIn(row["id"], self.choice()["why"])

    def test_c5_no_rule_of_a_similar_scope(self):
        self.approved()
        for scope in (
            {"origin": "north", "format": "v2"},
            {"origin": "north"},
            {**SCOPE, "site": "s1"},
            {"origin": "North", "format": "v1"},
        ):
            self.assertEqual(self.run_it(scope=scope)["way"], "review", scope)

    def test_c6_a_failure_falls_back_and_is_not_tried_again(self):
        older = self.approved("older")
        newer = self.approved("newer", evidence="ev:2", settings={"fragile": "y"})
        out = self.run_it("boom", "secret-thing")
        self.assertEqual((out["variant"], out["output"]), (older, "older boom secret-thing"))
        self.assertIn(f"{newer} rejected before (exit 1)", out["why"])
        self.assertEqual(self.run_it()["variant"], older)
        stored = (home() / variants.REFUSED).read_text()
        self.assertIn("exit 1", stored)
        self.assertNotIn("secret-thing", stored)
        third = self.approved("third", evidence="ev:3")
        self.assertEqual(self.run_it()["variant"], third)

    def test_c6_an_input_it_cannot_decide_does_not_reject_it(self):
        ident = self.approved()
        out = self.run_it("unclear")
        self.assertEqual(out["way"], "review")
        self.assertEqual(self.run_it()["variant"], ident)

    def test_c6_a_mandate_whose_check_fails_rejects_its_variant(self):
        ident = self.approved()
        file = self.root / "check"
        file.write_text('#!/bin/sh\n[ "$1" = ok ]\n')
        kept.keep("never", file, "Passes only its sample", sample=["ok"])
        task = self.task(
            because="needs judgement", variant=ident, scope=SCOPE, budget=2, checks=["c1=never"]
        )
        j.delegate(task)
        self.assertIn("learned", j.deliver(task, self.dest)["review"])
        out = self.run_it()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{ident} rejected before (check c1 failed)", out["why"])
        self.assertRaisesRegex(Stop, "failed a check", j.delegate, task, change="retry")

    def test_c7_the_lesson_of_a_review_names_variant_tool_and_evidence(self):
        ident = self.approved()
        task = self.task(because="needs judgement", variant=ident, scope=SCOPE)
        j.delegate(task)
        j.deliver(task, self.dest)
        digest = j.load(task)["delivery"]["sha256"]
        out = j.review(task, digest, "s2-reviewer", ["c1=L1 ok", "c2=L1 ok"])
        (row,) = out["learned"]["proposals"]
        sha = kept.show("echo-tool")["digest"]
        for part in (ident, f"echo-tool@{sha}", "ev:1"):
            self.assertIn(part, row["text"])

    def test_c7_a_mandate_cannot_use_one_that_is_not_in_force(self):
        ident = self.approved()
        task = self.task(because="needs judgement", variant=ident, scope=SCOPE)
        self.withdraw(ident)
        self.assertRaisesRegex(Stop, "withdrawn", j.delegate, task)
        self.assertRaisesRegex(
            Stop, "withdrawn", self.task, because="x", variant=ident, scope=SCOPE
        )

    def marked(self, scope=None):
        """A variant with a mark of its own in every field of its card that holds words."""
        marks = {
            "task": "zebratask",
            "scope": "zebrascope",
            "settings": "zebrasetting",
            "evidence": "ev:zebraevidence",
            "invalid_if": "Zebrainvalid changes.",
        }
        # The others are the name and digest of a kept tool, and identifiers of notes. A new field
        # of the card has to take its side here.
        self.assertEqual(set(marks) | {"tool", "digest", "source_note"}, set(variants.CARD))
        scope = scope or {"origin": marks["scope"]}
        out = must(
            variants.propose(
                marks["task"],
                scope,
                "echo-tool",
                {"tag": marks["settings"]},
                [marks["evidence"]],
                marks["invalid_if"],
                "test",
            )
        )
        return out["observe"][0]["record_id"], scope, [*marks.values(), "Zebrainvalid"]

    def kept_by_savia(self):
        """Every byte that Savia2 keeps by itself, outside the files of the memory."""
        theirs = (".sqlite", ".sqlite-wal", ".sqlite-shm", ".withdrawn", ".md")
        return {
            str(p.relative_to(home())): p.read_bytes().decode("utf-8", "replace")
            for p in home().rglob("*")
            if p.is_file() and not p.name.endswith(theirs)
        }

    def test_c4_nothing_of_a_retired_variant_stays_or_shows(self):
        ident, scope, marks = self.marked()
        ready = self.task(because="x", variant=ident, scope=scope)
        gone = self.task(because="x", variant=ident, scope=scope)
        j.cancel(gone, "not needed")
        done = self.task(because="x", variant=ident, scope=scope)
        j.delegate(done)
        j.deliver(done, self.dest)
        digest = j.load(done)["delivery"]["sha256"]
        learned = j.review(done, digest, "s2-reviewer", ["c1=L1 ok", "c2=L1 ok"])["learned"]
        self.assertIn("ev:zebraevidence", learned["proposals"][0]["text"])
        shown = j.show(ready)
        self.assertTrue(shown["valid"])
        self.assertEqual(shown["variant"]["settings"], {"tag": "zebrasetting"})
        variants.pick("zebratask", scope)
        self.withdraw(ident)
        outputs = {
            "ready": j.show(ready),
            "cancelled": j.show(gone),
            "reviewed": j.show(done),
            "pending": proposals.pending(),
            "same scope": variants.pick("zebratask", scope)[1],
            "other scope": variants.pick("zebratask", {"origin": "east"})[1],
        }
        # The scope asked for is the caller's own word, so the lines that say it are left aside.
        outputs["same scope"] = outputs["same scope"].replace("origin=zebrascope", "")
        for where, out in {**outputs, **self.kept_by_savia()}.items():
            said = json.dumps(out).replace("zebratask with", "")
            for mark in marks:
                self.assertNotIn(mark, said, where)
        (lesson,) = proposals.pending()["proposals"]
        self.assertIn(ident, lesson["text"])

    def test_c4_an_approved_lesson_of_a_retired_variant_is_not_repeated(self):
        ident, scope, marks = self.marked()
        task = self.task(because="x", variant=ident, scope=scope)
        j.delegate(task)
        j.deliver(task, self.dest)
        digest = j.load(task)["delivery"]["sha256"]
        must(j.review(task, digest, "s2-reviewer", ["c1=L1 ok", "c2=L1 ok"])["learned"])
        self.assertIn(f"Variant {ident}", json.dumps(mem.recall("review for", 5)))
        self.withdraw(ident)
        told = mem.experience("meeting-agreements")
        self.assertIn("lost its source", json.dumps(told))
        for out in (told, mem.recall("review for", 5)):
            self.assertNotIn("zebraevidence", json.dumps(out))
            self.assertNotIn("echo-tool@", json.dumps(out))
            self.assertNotIn(f"Variant {ident}", json.dumps(out))

    def test_c4_a_withdrawal_that_waits_does_not_show_the_scope(self):
        ident, scope, _ = self.marked()
        self.waiting(ident)
        why = variants.pick("zebratask", {"origin": "east"})[1]
        self.assertIn(f"{ident} has a withdrawal approved", why)
        self.assertNotIn("zebrascope", why)
        with self.assertRaises(Stop) as stop:
            self.task(because="x", variant=ident, scope={"origin": "east"})
        self.assertIn("withdrawal approved", str(stop.exception))
        self.assertNotIn("zebrascope", str(stop.exception))

    def test_c3_a_damaged_local_file_is_not_blamed_on_the_memory(self):
        self.approved()
        self.run_it()
        for file in (variants.SEEN, variants.REFUSED):
            path = home() / file
            before = path.read_bytes() if path.exists() else None
            path.write_bytes(b"{not json")
            path.chmod(0o600)
            why = self.choice()["why"]
            self.assertIn(f"{file} of your profile is damaged", why, file)
            self.assertNotIn("memory did not answer", why, file)
            path.write_bytes(before) if before else path.unlink()

    def test_public_commands(self):
        ident = self.approved()
        args = ["--scope", "origin=north", "--scope", "format=v1"]
        out = self.cli("variant", "run", "sort-parts", *args, "--", "--odd", "b")
        self.assertEqual((out["variant"], out["output"]), (ident, "one --odd b"))
        said = self.cli("how", "sort parts", *args)
        self.assertEqual(said["variant"], ident)
        self.assertIn("variant run sort-parts", said["run"])
        self.assertNotIn("[variant:", json.dumps(ways.how("sort parts")))
        mandate = ["task", "create", "meeting-agreements", "Sort the parts", "--criterion", "Done"]
        mandate += ["--because", "needs judgement", "--variant", ident]
        self.assertIn("--scope", json.dumps(self.cli(*mandate, rc=2)))
        self.assertEqual(self.cli(*mandate, *args)["state"], "ready")


class CameBack(Base):
    """A folder of notes can get back a file that was withdrawn: a copy, or a synchronisation."""

    def withdraw_and_restore(self, ident):
        files = [p for p in (self.root / "dome").rglob("*") if p.is_file()]
        before = {p: p.read_bytes() for p in files}
        self.withdraw(ident)
        for path, data in before.items():
            path.write_bytes(data)
        self.assertTrue(variants.live(ct.configuration(), [ident])[ident])

    def test_c4_a_withdrawn_variant_stays_withdrawn(self):
        ident = self.approved()
        self.withdraw_and_restore(ident)
        out = self.choice()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{ident} withdrawn", out["why"])

    def test_c4_a_withdrawn_source_stays_withdrawn(self):
        lesson = must(mem.remember([{"text": "North pads parts.", "source": "t"}]))
        source = lesson["observe"][0]["record_id"]
        ident = self.approved(from_note=source)
        self.withdraw_and_restore(source)
        out = self.choice()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{ident} its source note was withdrawn", out["why"])
        self.assertRaisesRegex(Stop, "not in force", self.propose, from_note=source)


class WithdrawnOutside(Base):
    """Another program takes the note out of the memory: nothing here is told."""

    def test_c4_a_pending_lesson_loses_the_evidence(self):
        before = set((self.root / "dome").rglob("*.md"))
        ident = self.approved(evidence="ev:zebraevidence")
        (note,) = set((self.root / "dome").rglob("*.md")) - before
        task = self.task(because="x", variant=ident, scope=SCOPE)
        j.delegate(task)
        j.deliver(task, self.dest)
        digest = j.load(task)["delivery"]["sha256"]
        j.review(task, digest, "s2-reviewer", ["c1=L1 ok", "c2=L1 ok"])
        (lesson,) = proposals.pending()["proposals"]
        self.assertIn("ev:zebraevidence", lesson["text"])
        note.unlink()
        (lesson,) = proposals.pending()["proposals"]
        self.assertNotIn("zebraevidence", lesson["text"])
        self.assertIn(ident, lesson["text"])


@needs_node
class OwnCortex(Chosen):
    def choose(self):
        setup.answer("memory", "own")


@needs_fields
class NewCortex(Chosen):
    def choose(self):
        components.use("cortex", repo=EDITION)
        setup.answer("memory", "own")

    def test_c4_a_corrected_one_is_no_longer_in_force(self):
        ident = self.approved()
        self.assertEqual(self.choice()["variant"], ident)
        yes(mem.change([{"text": "Nothing to choose now.", "source": "t"}], ident, 1, "wrong"))
        self.assertIn(f"{ident} withdrawn", self.choice()["why"])

    def test_c4_every_variant_that_waits_to_be_replaced_is_out(self):
        first = self.approved()
        south = {"origin": "south", "format": "v1"}
        second = self.approved(scope=south)
        self.waiting(first, second)
        for ident, scope in ((first, SCOPE), (second, south)):
            out = self.run_it(scope=scope)
            self.assertEqual(out["way"], "review", scope)
            self.assertIn(f"{ident} has a withdrawal approved", out["why"])

    def test_c4_every_source_that_waits_to_be_replaced_is_out(self):
        other = self.lesson_note("South pads parts.")
        source = self.lesson_note("North pads parts.")
        ident = self.approved(from_note=source)
        self.waiting(other, source)
        out = self.run_it()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{ident} its source note has a withdrawal approved", out["why"])
