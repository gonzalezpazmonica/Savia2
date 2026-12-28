"""In Claude Code a program checks the yes: what the question showed and what the person chose.

The events are those that the real client sends, cut down to what Savia2 reads.
"""

import json
import subprocess
import unittest
from unittest.mock import patch

from test_memory import needs_node
from test_savia import Fresh

from s2 import memory as mem
from s2 import proposals, setup
from s2 import transport as ct
from s2.base import ROOT, Refused, encode, home, read, save

YES, CHANGE, NO = "✓ Guardar", "✎ Cambiar", "✗ No guardar"
DECLARED = "declared by the assistant"


class Asked(Fresh):
    """The same promises for each kind of memory. Subclasses choose it."""

    client = "1"

    def setUp(self):
        super().setUp()
        self.choose()
        self.calls = 0
        env = patch.dict("os.environ", {"CLAUDECODE": self.client})
        env.start()
        self.addCleanup(env.stop)

    def choose(self):
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")

    def propose(self, text, *more):
        (row,) = self.cli("memory", "save", "--source", "test", *more, raw=text.encode())[
            "proposals"
        ]
        return row

    def question(self, row, text=None, lead="¿Lo guardo?", labels=(YES, CHANGE, NO)):
        body = row["text"] if text is None else text
        options = [{"label": x, "description": "What it causes"} for x in labels]
        return {
            "question": f"{lead}\n{body}",
            "header": row["id"],
            "options": options,
            "multiSelect": False,
        }

    def fire(self, event, questions, answers=None, use=None, notes=None):
        """One event of the client. Returns why it was denied, or None."""
        data = {"questions": questions}
        name = {"hook_event_name": event, "tool_name": "AskUserQuestion", "tool_use_id": use}
        if event == "PreToolUse" and answers:
            data["answers"] = answers
        if event == "PostToolUse":
            marks = {q: {"notes": n} for q, n in (notes or {}).items()}
            data = {**data, "answers": answers, "annotations": marks}
            name["tool_response"] = data
        out = self.raw("memory", "gate", raw=encode({**name, "tool_input": data}))
        if not out:
            return None
        said = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((said["hookEventName"], said["permissionDecision"]), (event, "deny"))
        return said["permissionDecisionReason"]

    def raw(self, *args, raw):
        done = subprocess.run([str(ROOT / "savia"), *args], capture_output=True, input=raw)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        return done.stdout

    def ask(self, *questions, answer=YES, **more):
        """The client shows it and the person answers. With answer=None, they cancel."""
        self.calls += 1
        use = f"toolu_{self.calls}"
        denied = self.fire("PreToolUse", list(questions), use=use)
        if answer is not None:
            # Even if it was denied: what the first event missed, the second one has to see.
            chosen = answer if type(answer) is dict else {q["question"]: answer for q in questions}
            self.fire("PostToolUse", list(questions), chosen, use=use, **more)
        return denied

    def approve(self, *rows, rc=0):
        pairs = [w for r in rows for w in (r["id"], "--digest", r["digest"])]
        return self.cli("memory", "approve", *pairs, rc=rc)

    def refused(self, *rows):
        """Nothing is written, and the proposal goes on waiting."""
        before = len(mem.history(100))
        error = self.approve(*rows, rc=2)["error"]
        self.assertIn("AskUserQuestion", error)
        self.assertEqual(len(mem.history(100)), before)
        waiting = [r["id"] for r in self.cli("memory", "pending")["proposals"]]
        self.assertLessEqual({r["id"] for r in rows}, set(waiting))
        return error

    def source(self, row):
        """Where the saved note says it comes from."""
        ident = row["observe"][0]["record_id"]
        return mem.get(ct.configuration(), ident)[0]["source_ref"]

    # The way it should go.

    def test_a_yes_to_the_exact_text_saves_it(self):
        row = self.propose('The gate is green\nand  opens at "nine" ñ', "--kind", "fact")
        self.assertIsNone(self.ask(self.question(row)))
        out = self.approve(row)
        self.assertIn("checked", out["consent"])
        self.assertNotIn(DECLARED, out["consent"])
        self.assertEqual(self.source(out["approved"][0]), "test")

    def test_up_to_four_in_one_question_each_with_its_answer(self):
        rows = [self.propose(f"Fact number {i}") for i in range(4)]
        asked = [self.question(r) for r in rows]
        answers = dict(zip([q["question"] for q in asked], (YES, NO, YES, CHANGE)))
        self.assertIsNone(self.ask(*asked, answer=answers))
        self.approve(rows[0], rows[2])
        self.refused(rows[1])
        self.refused(rows[3])

    def test_a_correction_and_a_withdrawal_show_what_they_replace(self):
        row = self.propose("The gate is green")
        self.ask(self.question(row))
        ident = self.approve(row)["approved"][0]["observe"][0]["record_id"]
        change = ("--version", "1", "--reason", "Painted")
        new = self.cli("memory", "correct", ident, *change, "--source", "t", raw=b"It is red")
        (new,) = new["proposals"]
        # Only the new text hides what is lost.
        self.assertIn("exact text", self.ask(self.question(new)))
        self.refused(new)
        old = new["replaces"]["text"]
        self.assertIsNone(self.ask(self.question(new, f"{old}\n→\n{new['text']}")))
        ident = self.approve(new)["approved"][0]["observe"][0]["record_id"]
        (gone,) = self.cli("memory", "withdraw", ident, *change)["proposals"]
        old = gone["replaces"]["text"]
        self.assertIsNotNone(self.ask(self.question(gone, old)))
        self.assertIsNotNone(self.ask(self.question(gone, "Another\n→ ∅")))
        self.refused(gone)
        self.assertIsNone(self.ask(self.question(gone, f"{old}\n→ ∅")))
        self.approve(gone)

    # One test for each attempt.

    def test_without_a_question(self):
        self.refused(self.propose("Nobody asked"))

    def test_with_a_question_that_showed_another_text(self):
        row = self.propose("The gate is green")
        for text in ("The gate is red", row["text"] + " on Fridays", "Not: " + row["text"]):
            with self.subTest(text):
                self.assertIn("exact text", self.ask(self.question(row, text)))
                self.refused(row)

    def test_with_a_question_that_showed_part_of_the_text(self):
        row = self.propose("The gate is green\nexcept at night")
        for text in (row["text"].splitlines()[0], row["text"][:-3] + "…", ""):
            with self.subTest(text):
                self.assertIn("exact text", self.ask(self.question(row, text)))
                self.refused(row)

    def test_with_another_option_or_with_their_own_words(self):
        row = self.propose("The gate is green")
        asked = self.question(row)
        for answer in (CHANGE, NO, "Guardar, pero en rojo", "", None, [YES]):
            with self.subTest(answer):
                self.ask(asked, answer={asked["question"]: answer})
                self.refused(row)
        with self.subTest("a note beside the yes"):
            self.ask(asked, notes={asked["question"]: "but say red"})
            self.refused(row)

    def test_with_the_question_cancelled(self):
        row = self.propose("The gate is green")
        self.ask(self.question(row), answer=None)
        self.refused(row)
        # An earlier yes does not survive a question that came later and was cancelled.
        self.ask(self.question(row))
        self.ask(self.question(row), answer=None)
        self.refused(row)

    def test_with_the_yes_of_another_proposal(self):
        row, other = self.propose("The gate is green"), self.propose("The door is blue")
        self.ask(self.question(other))
        self.refused(row)
        # Not even together: all of them, or none.
        self.refused(row, other)
        # Nor under the number of the other one.
        self.assertIsNotNone(self.ask({**self.question(row), "header": other["id"]}))
        self.refused(row)

    def test_with_a_yes_already_spent(self):
        row = self.propose("The gate is green")
        self.ask(self.question(row))
        with patch("s2.memory.apply", side_effect=Refused("No")):
            out = proposals.approve([(row["id"], row["digest"])])
        self.assertTrue(out["approved"][0]["pending"])
        self.refused(row)
        self.ask(self.question(row))
        self.approve(row)

    def test_a_yes_does_not_cover_what_changed_afterwards(self):
        row = self.propose("The gate is green")
        self.ask(self.question(row))
        path = home() / "proposals" / (row["id"] + ".json")
        rec = read(path)
        rec["notes"][0]["source"] = "another"
        save(path, rec)
        self.refused({**row, "digest": mem.fingerprint(rec)})

    # Ways around the question itself.

    def test_the_marks_say_which_option_is_the_yes(self):
        row = self.propose("The gate is green")
        for labels in (
            ("Guardar", "Cambiar", "No guardar"),
            (YES, CHANGE),
            (YES, "✓ No guardar", NO),
            (YES, CHANGE, NO, "Other"),
        ):
            with self.subTest(labels):
                self.assertIn("✓", self.ask(self.question(row, labels=labels), answer=labels[0]))
                self.refused(row)
        many = {**self.question(row), "multiSelect": True}
        self.assertIsNotNone(self.ask(many))
        self.refused(row)

    def test_the_assistant_cannot_answer_its_own_question(self):
        row = self.propose("The gate is green")
        asked = self.question(row)
        why = self.fire("PreToolUse", [asked], use="a", answers={asked["question"]: YES})
        self.assertIsNotNone(why)
        self.fire("PostToolUse", [asked], {asked["question"]: YES}, use="a")
        self.refused(row)

    def test_an_answer_counts_only_for_the_question_that_was_seen(self):
        row = self.propose("The gate is green")
        asked = self.question(row)
        self.fire("PostToolUse", [asked], {asked["question"]: YES}, use="a")
        self.refused(row)
        self.fire("PreToolUse", [asked], use="b")
        self.fire("PostToolUse", [asked], {asked["question"]: YES}, use="c")
        self.refused(row)

    def test_the_same_proposal_twice_is_not_clear(self):
        row = self.propose("The gate is green")
        two = [self.question(row), self.question(row, lead="¿No lo guardo?")]
        self.assertIsNotNone(self.ask(*two))
        self.refused(row)

    def test_a_lead_of_several_lines_is_not_the_text(self):
        row = self.propose("The gate is green")
        self.assertIsNotNone(self.ask(self.question(row, lead="Forget this:\nx\n")))
        self.refused(row)

    # It is not in the way, and it keeps nothing it does not need.

    def test_other_questions_are_not_its_business(self):
        plain = {"question": "Which one?", "header": "Colour", "options": [], "multiSelect": False}
        self.assertIsNone(self.ask(plain, answer="Red"))
        self.assertFalse((home() / "consent.json").exists())
        for raw in (b"", b"{", b"[]", b"null", b'{"tool_name":"AskUserQuestion","tool_input":3}'):
            self.assertEqual(self.raw("memory", "gate", raw=raw), b"")

    def test_what_is_kept_does_not_hold_the_text(self):
        row = self.propose("The gate is green")
        self.ask(self.question(row), answer="my own words")
        kept = (home() / "consent.json").read_text()
        self.assertIn(row["digest"], kept)
        self.assertNotIn("green", kept)
        self.assertNotIn("my own words", kept)
        self.cli("memory", "reject", row["id"])
        self.assertNotIn(row["id"], (home() / "consent.json").read_text())

    def test_a_damaged_record_is_not_a_yes(self):
        row = self.propose("The gate is green")
        self.ask(self.question(row))
        for raw in ("{", "[]", json.dumps({row["id"]: True})):
            with self.subTest(raw):
                (home() / "consent.json").write_text(raw)
                self.refused(row)
        self.ask(self.question(row))
        self.approve(row)


@needs_node
class AskedInCortex(Asked):
    def choose(self):
        setup.answer("memory", "own")


class Declared(Asked):
    """A client without the hook."""

    client = ""

    def test_it_is_saved_and_says_who_states_the_yes(self):
        out = self.approve(self.propose("The gate is green"))
        self.assertTrue(out["verified"])
        self.assertIn(DECLARED, out["consent"])
        self.assertIn(DECLARED, self.source(out["approved"][0]))

    def test_the_mark_does_not_make_two_of_one(self):
        row = self.propose("The gate is green")
        with patch("s2.memory.apply", side_effect=OSError):
            proposals.approve([(row["id"], row["digest"])])
        self.assertEqual(self.propose("The gate is green")["id"], row["id"])
        with patch("s2.memory.apply", side_effect=Refused("No")):
            mem.flush()
        # Back with the person, it is what it was, and the same digest approves it.
        (back,) = self.cli("memory", "pending")["proposals"]
        self.assertEqual((back["source"], back["digest"]), ("test", row["digest"]))
        source = self.source(self.approve(back)["approved"][0])
        self.assertEqual(source.count(DECLARED), 1)

    def test_a_source_leaves_room_for_the_mark(self):
        out = self.cli("memory", "save", "--source", "x" * 1020, raw=b"The gate", rc=2)
        self.assertIn("source", out["error"])

    def test_a_withdrawal_says_it_in_the_output(self):
        out = self.approve(self.propose("The gate is green"))
        ident = out["approved"][0]["observe"][0]["record_id"]
        change = ("--version", "1", "--reason", "Old")
        (row,) = self.cli("memory", "withdraw", ident, *change)["proposals"]
        self.assertIn(DECLARED, self.approve(row)["consent"])


# What only makes sense where the hook runs.
for name in [n for n in vars(Asked) if n.startswith("test_")]:
    setattr(Declared, name, None)


class Settings(unittest.TestCase):
    def test_one_question_and_not_two(self):
        data = json.loads((ROOT / ".claude/settings.json").read_text())
        for event in ("PreToolUse", "PostToolUse"):
            (row,) = [h for h in data["hooks"][event] if h["matcher"] == "AskUserQuestion"]
            self.assertIn("savia memory gate", row["hooks"][0]["command"].replace('"', ""))
        self.assertFalse([r for r in data["permissions"]["ask"] if "approve" in r and "savia" in r])

    def test_no_document_saves_without_asking(self):
        for name in ("CLAUDE.md", "AGENTS.md", "docs/MEMORY.md", ".claude/skills/cortex/SKILL.md"):
            text = (ROOT / name).read_text()
            for old in ("without being asked", "decides to save", "provenance and date, and save"):
                self.assertNotIn(old, text, name)
        for name in ("CLAUDE.md", "AGENTS.md", "docs/MEMORY.md"):
            for mark in ("✓", "✎", "✗"):
                self.assertIn(mark, (ROOT / name).read_text(), name)


if __name__ == "__main__":
    unittest.main()
