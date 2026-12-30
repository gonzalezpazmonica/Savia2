"""A variant is an approved note that chooses a kept tool for a declared scope, and can be undone."""

import json
from unittest.mock import patch

from test_fields import EDITION, needs_fields
from test_memory import needs_node
from test_savia import Fresh, must, yes

from s2 import components, kept, setup, variants, ways
from s2 import jobs as j
from s2 import memory as mem
from s2.base import Stop, home

# Prints its settings and arguments. It can fail, or say it cannot decide.
TOOL = """#!/usr/bin/env python3
import json, sys
settings = json.loads(sys.argv[1].removeprefix("--settings="))
if "boom" in sys.argv[2:] and settings.get("fragile"):
    sys.exit(1)
if "unclear" in sys.argv[2:]:
    sys.exit(3)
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
        task = self.task(because="needs judgement", variant=ident, budget=2, checks=["c1=never"])
        j.delegate(task)
        self.assertIn("learned", j.deliver(task, self.dest)["review"])
        out = self.run_it()
        self.assertEqual(out["way"], "review")
        self.assertIn(f"{ident} rejected before (check c1 failed)", out["why"])
        self.assertRaisesRegex(Stop, "failed a check", j.delegate, task, change="retry")

    def test_c7_the_lesson_of_a_review_names_variant_tool_and_evidence(self):
        ident = self.approved()
        task = self.task(because="needs judgement", variant=ident)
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
        task = self.task(because="needs judgement", variant=ident)
        self.withdraw(ident)
        self.assertRaisesRegex(Stop, "withdrawn", j.delegate, task)
        self.assertRaisesRegex(Stop, "withdrawn", self.task, because="x", variant=ident)

    def test_public_commands(self):
        ident = self.approved()
        args = ["--scope", "origin=north", "--scope", "format=v1"]
        out = self.cli("variant", "run", "sort-parts", *args, "--", "--odd", "b")
        self.assertEqual((out["variant"], out["output"]), (ident, "one --odd b"))
        said = self.cli("how", "sort parts", *args)
        self.assertEqual(said["variant"], ident)
        self.assertIn("variant run sort-parts", said["run"])
        self.assertNotIn("[variant:", json.dumps(ways.how("sort parts")))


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
