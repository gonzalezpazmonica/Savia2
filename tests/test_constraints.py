"""A result is not presented as viable while someone it affects has a constraint to resolve.

Every person and date is invented. The case: a new split of two shifts meets its criterion, both
are covered, and one of the two people cannot work the shift they were given.
"""

import contextlib
import io
import os
import subprocess
import sys
import tarfile
import unittest
from unittest.mock import patch

import test_upgrade
from test_memory import needs_node
from test_savia import HANG, Fresh, must, yes

from s2 import catalog, kept, projects, proposals, recall, setup, start, ways
from s2 import jobs as j
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Stop, encode, parse

GOAL = "Propose a new split of two shifts"
CRITERION = "Cover both shifts"
DRAFT = "A covers the morning. B covers the afternoon. B cannot work that afternoon."
PROOF = "c1=Line 1 names one person for each shift."
IMPEDES = "Not available the afternoon of 2027-01-08"
NOTE = "[constraint:p-b] " + IMPEDES
HELD = "unresolved_constraint"


class Constrained(Fresh):
    """The same promises for each kind of memory. Subclasses choose it."""

    def setUp(self):
        super().setUp()
        self.choose()
        self.dest.write_text(DRAFT)

    def choose(self):
        (self.root / "dome" / "notes").mkdir(parents=True)
        setup.answer("memory", f"dome:{self.root / 'dome'}")

    @contextlib.contextmanager
    def away(self):
        """The memory cannot be read."""
        (self.root / "dome").rename(self.root / "gone")
        try:
            yield
        finally:
            (self.root / "gone").rename(self.root / "dome")

    def note(self, text=NOTE):
        (row,) = must(mem.remember([{"text": text, "source": "rota"}]))["observe"]
        return row["record_id"], row["version"]

    def withdraw(self, ident, version):
        must(mem.change([], ident, version, "No longer holds"))

    def delivered(self, affects=("p-a", "p-b"), **more):
        ident = j.create("meeting-agreements", GOAL, [CRITERION], affects=affects, **more)["id"]
        j.delegate(ident)
        return ident, j.deliver(ident, self.dest)["sha256"]

    def review(self, ident, digest, failure=None):
        return j.review(ident, digest, "other", [PROOF], failure)

    def project(self, name, memory=None):
        repo = self.root / name
        repo.mkdir(exist_ok=True)
        if name not in projects.table():
            projects.add(name, [repo], memory)
        return patch.dict(os.environ, {"SAVIA2_PROJECT": name})

    def test_the_two_shifts_are_covered_and_not_viable(self):
        note, _ = self.note()
        ident, digest = self.delivered()
        out = self.review(ident, digest)
        self.assertEqual(out["state"], HELD)
        self.assertEqual((out["criteria_met"], out["viable"]), (True, False))
        self.assertEqual(
            out["constraints"],
            [{"who": "p-b", "reference": note, "text": "[shared] " + NOTE}],
        )
        self.assertFalse(out["authorises_publication"])
        self.assertNotIn("learned", out)
        # Nothing of the note is stored with the task, and the task stays open.
        self.assertNotIn(IMPEDES.encode(), encode(j.load(ident)))
        self.assertEqual(j.load(ident)["state"], "delivered")
        self.assertIn(ident, [row["id"] for row in j.pending()])

    def test_task_show_says_it_too(self):
        note, _ = self.note()
        ident, digest = self.delivered()
        self.review(ident, digest)
        shown = j.show(ident)
        self.assertEqual((shown["state"], shown["viable"], shown["valid"]), (HELD, False, True))
        self.assertTrue(shown["criteria_met"])
        self.assertEqual(shown["constraints"][0]["reference"], note)

    def test_through_the_terminal(self):
        note, _ = self.note()
        made = self.cli(
            "task",
            "create",
            "meeting-agreements",
            GOAL,
            "--criterion",
            CRITERION,
            "--affects",
            "p-a",
            "--affects",
            "p-b",
        )
        ident = made["id"]
        self.cli("task", "delegate", ident)
        digest = self.cli("task", "deliver", ident, str(self.dest))["sha256"]
        out = self.cli("task", "review", ident, "--sha", digest, "--by", "other", "--proof", PROOF)
        self.assertEqual((out["state"], out["constraints"][0]["reference"]), (HELD, note))
        self.assertEqual(self.cli("task", "show", ident)["state"], HELD)

    def test_when_tools_decide_every_criterion(self):
        note, version = self.note()
        script = self.root / "cover.sh"
        script.write_text('#!/bin/sh\ngrep -q morning "$1" && echo covered\n')
        kept.keep("cover", script, "Check both shifts", sample=[str(self.dest)])
        ident = j.create(
            "meeting-agreements", GOAL, [CRITERION], checks=["c1=cover"], affects=["p-b"]
        )["id"]
        j.delegate(ident)
        out = j.deliver(ident, self.dest)["review"]
        self.assertEqual((out["state"], out["constraints"][0]["reference"]), (HELD, note))
        # A second delivery that cannot be reviewed does not keep the evidence of the first.
        with patch.object(mem, "constraints", side_effect=Stop("away")):
            self.assertRaises(Stop, j.deliver, ident, self.dest)
        self.assertNotIn("review", j.load(ident))
        self.withdraw(note, version)
        # Delivering again is how a task decided by tools is reviewed again.
        self.assertEqual(j.deliver(ident, self.dest)["review"]["state"], "reviewed")

    def test_without_the_option_everything_is_as_before(self):
        self.note()
        ident = j.create("meeting-agreements", GOAL, [CRITERION])["id"]
        self.assertNotIn("affects", j.load(ident))
        j.delegate(ident)
        out = self.review(ident, j.deliver(ident, self.dest)["sha256"])
        self.assertEqual(out["state"], "reviewed")
        shown = j.show(ident)
        for key in ("viable", "constraints", "criteria_met", "affects"):
            self.assertNotIn(key, out)
            self.assertNotIn(key, shown)

    def test_only_those_the_task_names(self):
        # B is named in the goal, the draft and the note, and not as affected.
        self.note()
        ident, digest = self.delivered(affects=["p-a"])
        self.assertEqual(self.review(ident, digest)["state"], "reviewed")
        self.assertNotIn("viable", j.show(ident))
        # A note that only mentions the mark further on is not a constraint.
        self.note("Write constraints as [constraint:p-a] and then what they prevent")
        self.assertNotIn("viable", j.show(ident))

    def test_how_the_mark_is_written_does_not_matter(self):
        note, _ = self.note("[Constraint: P-B] " + IMPEDES)
        ident, digest = self.delivered()
        self.assertEqual(self.review(ident, digest)["constraints"][0]["reference"], note)

    def test_identifiers_are_opaque(self):
        for bad in (["Person B"], ["p-b", "p-b"], ["b@example.org"], [f"p-{n}" for n in range(9)]):
            with self.subTest(bad):
                self.assertRaises(Stop, self.delivered, affects=bad)

    def test_a_refuted_delivery_says_it_too_and_work_goes_on(self):
        note, _ = self.note()
        ident, digest = self.delivered(budget=2)
        out = self.review(ident, digest, "B was given a shift they cannot work")
        self.assertEqual((out["state"], out["viable"]), ("refuted", False))
        self.assertEqual(out["constraints"][0]["reference"], note)
        self.assertEqual(j.delegate(ident, change="Swap the shifts")["package"]["attempts"], 2)

    def test_a_constraint_saved_after_the_review(self):
        ident, digest = self.delivered()
        self.assertEqual(self.review(ident, digest)["state"], "reviewed")
        self.note()
        shown = j.show(ident)
        self.assertEqual((shown["state"], shown["viable"]), (HELD, False))

    def outputs(self, ident, note):
        """Everything this piece can say about a task."""
        return {
            "show": j.show(ident),
            "impact": j.impact(note),
            "start": start.start(),
            "pending": j.pending(),
        }

    def test_what_is_withdrawn_does_not_come_back(self):
        note, version = self.note()
        ident, digest = self.delivered()
        held = self.review(ident, digest)
        self.assertIn(IMPEDES, encode(held).decode())
        self.withdraw(note, version)
        said = self.outputs(ident, note)
        self.assertNotIn("viable", said["show"])
        # The next review passes, and everything after it.
        said["review"] = self.review(ident, digest)
        self.assertEqual(said["review"]["state"], "reviewed")
        said.update({"after " + k: v for k, v in self.outputs(ident, note).items()})
        said["task"] = j.load(ident)
        for name, value in said.items():
            with self.subTest(output=name):
                raw = encode(value).decode()
                self.assertNotIn(IMPEDES, raw)
                self.assertNotIn(HELD, raw)
                self.assertNotIn('"constraints"', raw)

    def lesson(self, failure=None, **more):
        """A task reviewed with nothing against it, and what it proposes to learn."""
        ident, digest = self.delivered(**more)
        return ident, self.review(ident, digest, failure)["learned"]

    def said_of_the_task(self):
        """Every way a lesson can be read back. A new one belongs in this list."""
        words = "split of two shifts review"
        found = {
            "recall": mem.recall(words)["notes"],
            "class": mem.recall("[other]")["notes"],
            "start": start.start()["memory"],
            "how": ways.how(words)["known"],
            "experience": mem.experience("meeting-agreements"),
            "method": catalog.show("meeting-agreements")["experience"],
        }
        row = next(n for n in found["class"] if "[method:" in n["text"])
        found["read"] = mem.view(row["id"])
        # History needs a newer Cortex: what it would answer is stood in for.
        with patch.object(recall, "versions", return_value={"id": row["id"], "versions": []}):
            found["history"] = mem.view(row["id"], history=True)
        return {name: encode(value).decode() for name, value in found.items()}

    def test_a_lesson_says_it_too(self):
        for failure in (None, "One shift was left empty"):
            with self.subTest(failure=failure):
                _, learned = self.lesson(failure, budget=2)
                must(learned)
        note, version = self.note()
        for name, raw in self.said_of_the_task().items():
            with self.subTest(output=name):
                self.assertIn(HELD, raw)
                self.assertIn(note, raw)
        self.withdraw(note, version)
        for name, raw in self.said_of_the_task().items():
            with self.subTest(withdrawn=name):
                self.assertNotIn(HELD, raw)
                self.assertNotIn(IMPEDES, raw)

    def test_a_lesson_never_carries_the_text_of_the_constraint(self):
        with self.project("alpha"):
            _, learned = self.lesson()
            must(learned)
            self.note()
        with self.project("beta"):
            (said,) = mem.experience("meeting-agreements")
            self.assertIn(HELD, said)
            self.assertNotIn(IMPEDES, said)
            self.assertNotIn(GOAL, said)

    def test_a_lesson_waiting_for_a_yes_says_it_too(self):
        self.lesson()
        note, _ = self.note()
        (row,) = proposals.pending()["proposals"]
        self.assertEqual((row["task"]["state"], row["task"]["viable"]), (HELD, False))
        self.assertEqual(row["task"]["constraints"], [{"reference": note}])

    def test_a_lesson_whose_constraints_cannot_be_asked(self):
        _, learned = self.lesson()
        must(learned)
        with patch.object(mem, "constraints", side_effect=Stop("away")):
            (said,) = mem.experience("meeting-agreements")
        self.assertIn("constraints_not_checked", said)

    def test_a_held_task_is_not_listed_as_delivered(self):
        note, version = self.note()
        ident, digest = self.delivered()
        self.assertEqual(self.states(ident), ("delivered", "delivered", "delivered"))
        self.review(ident, digest)
        self.assertEqual(self.states(ident), (HELD, HELD, HELD))
        self.withdraw(note, version)
        self.assertEqual(self.states(ident), ("delivered", "delivered", "delivered"))

    def test_impact_of_a_task_reviewed_before_the_constraint(self):
        source, _ = self.note("The rota has two shifts")
        ident, digest = self.delivered(refs=[source])
        self.review(ident, digest)
        self.note()
        self.assertEqual(j.impact(source)["revalidate"][0]["last_state"], HELD)

    def states(self, ident):
        rows = (start.start()["open_tasks"], self.cli("task", "open"), j.pending())
        return tuple(r["state"] for found in rows for r in found if r["id"] == ident)

    def test_more_constraint_notes_than_one_search_reaches(self):
        note, _ = self.note("[constraint: p-b] " + IMPEDES)
        others = [{"text": f"[constraint:p-{n}x] Away", "source": "rota"} for n in range(51)]
        for first in range(0, len(others), 10):
            must(mem.remember(others[first : first + 10]))
        ident, digest = self.delivered()
        out = self.review(ident, digest)
        self.assertEqual(out["state"], HELD)
        self.assertEqual([c["reference"] for c in out["constraints"]], [note])

    def test_when_they_cannot_all_be_read_nothing_passes(self):
        """A memory that stops at its window and gives no way further back."""
        ident, digest = self.delivered()
        cut = [([], False), ([], False), ([], True)]
        with patch.object(recall, "gather", return_value=(cut, None, None, None, [])):
            with self.assertRaisesRegex(Stop, "too many constraint notes"):
                self.review(ident, digest)
        self.assertEqual(j.load(ident)["state"], "delivered")

    def test_marks_after_labels_and_with_spaces(self):
        for text in ("[lesson] [fact] [constraint:p-b] ", "[constraint :p-b] "):
            with self.subTest(text):
                note, version = self.note(text + IMPEDES)
                ident, digest = self.delivered()
                self.assertEqual(self.review(ident, digest)["constraints"][0]["reference"], note)
                self.withdraw(note, version)

    def test_a_mark_that_will_not_count_is_warned_of(self):
        for text, warned in (
            ("Note: [constraint:p-b] " + IMPEDES, True),
            ("[constraint p-b] " + IMPEDES, True),
            (NOTE, False),
            ("An ordinary note", False),
        ):
            with self.subTest(text):
                done = mem.remember([{"text": text, "source": "rota"}])
                (row,) = done["proposals"]
                self.assertEqual("warning" in row, warned)
                self.assertNotIn(IMPEDES, row.get("warning", ""))
                yes(done)

    def test_a_task_that_tools_decided_and_is_held_can_be_refuted(self):
        self.note()
        script = self.root / "cover.sh"
        script.write_text('#!/bin/sh\ngrep -q morning "$1" && echo covered\n')
        kept.keep("cover", script, "Check both shifts", sample=[str(self.dest)])
        ident = j.create(
            "meeting-agreements",
            GOAL,
            [CRITERION],
            checks=["c1=cover"],
            affects=["p-b"],
            budget=2,
        )["id"]
        j.delegate(ident)
        digest = j.deliver(ident, self.dest)["sha256"]
        out = self.review(ident, digest, "B was given a shift they cannot work")
        self.assertEqual((out["state"], out["viable"]), ("refuted", False))
        self.assertEqual(j.delegate(ident, change="Swap the shifts")["package"]["attempts"], 2)

    def test_the_text_only_where_the_note_can_be_read(self):
        with self.project("alpha"):
            note, _ = self.note()
            ident, digest = self.delivered()
            self.assertIn(IMPEDES, encode(self.review(ident, digest)).decode())
        with self.project("beta"):
            # From another project the note stays out of sight.
            for out in (j.show(ident), self.review(ident, digest)):
                self.assertEqual((out["state"], out["viable"]), (HELD, False))
                self.assertEqual(
                    out["constraints"],
                    [{"reference": note, "note": "There is a constraint to resolve."}],
                )
                self.assertNotIn(IMPEDES, encode(out).decode())

    def test_a_constraint_of_another_project_is_not_applied(self):
        with self.project("alpha"):
            self.note()
        with self.project("beta"):
            ident, digest = self.delivered()
            self.assertEqual(self.review(ident, digest)["state"], "reviewed")

    def test_the_memory_of_the_task_is_the_one_asked(self):
        (self.root / "other").mkdir()
        ct.attach("client", "dome", path=str(self.root / "other"))
        with self.project("alpha", "client"):
            note, _ = self.note()
            ident, digest = self.delivered()
        out = self.review(ident, digest)
        self.assertEqual(out["state"], HELD)
        self.assertEqual(out["constraints"][0]["reference"], note)
        self.assertNotIn(IMPEDES, encode(out).decode())

    @unittest.skipIf(test_upgrade.unavailable(), "the code of origin/main cannot be had here")
    def test_a_task_made_by_main(self):
        older = self.root / "older"
        older.mkdir()
        packed = test_upgrade.git("archive", "--format=tar", test_upgrade.BASE).stdout
        with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
            safe = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            tar.extractall(older, **safe)
        made = subprocess.run(
            [sys.executable, "-B", str(older / "savia"), "task", "create"]
            + ["meeting-agreements", GOAL, "--criterion", CRITERION],
            capture_output=True,
            timeout=HANG,
        )
        self.assertEqual(made.returncode, 0, made.stderr[-300:])
        ident = parse(made.stdout)["id"]
        self.note()
        j.delegate(ident)
        digest = j.deliver(ident, self.dest)["sha256"]
        self.assertEqual(self.review(ident, digest)["state"], "reviewed")
        self.assertNotIn("viable", j.show(ident))

    def test_without_the_memory_nothing_passes(self):
        self.note()
        ident, digest = self.delivered()
        with self.away():
            self.assertRaises(Stop, self.review, ident, digest)
            self.assertEqual(j.load(ident)["state"], "delivered")
            shown = j.show(ident)
            self.assertEqual((shown["valid"], shown["viable"]), (False, False))
        self.assertEqual(self.review(ident, digest)["state"], HELD)


@needs_node
class InCortex(Constrained):
    def choose(self):
        setup.answer("memory", "own")

    def away(self):
        return patch.object(ct, "invoke", side_effect=Stop("away"))

    def test_a_corrected_constraint_shows_only_what_it_says_now(self):
        note, version = self.note()
        ident, digest = self.delivered()
        self.review(ident, digest)
        row = {"text": "[constraint:p-b] Not available on 2027-01-15", "source": "rota"}
        must(mem.change([row], note, version, "Another day"))
        raw = encode(self.review(ident, digest)).decode()
        self.assertIn("2027-01-15", raw)
        self.assertNotIn(IMPEDES, raw)


if __name__ == "__main__":
    unittest.main()
