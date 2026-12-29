"""Withdrawing the note of a tool turns the tool off. Anything short of that does not."""

import itertools
import json
import re
import shlex
import shutil
import unittest
from pathlib import Path
from unittest.mock import patch

from test_memory import needs_node
from test_savia import must, yes
from test_tools import ROWS, Bench

from s2 import contracts, kept, proposals, setup, start, ways
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Stop, home, read, save, sha

AWAY = {"side_effect": Stop("away")}
TWO = ROWS + "print('two')\n"


def alive(ident, script):
    """The notes in the memory that hold this script."""
    cards = [(r, json.loads(r["text"].split("\n", 1)[1])) for r in kept.notes("shop", ident)]
    return [r for r, card in cards if card["digest"] == sha(script.encode())]


def queued():
    return sorted((home() / mem.OUTBOX).glob("*.json"))


def forget(rows):
    for row in rows:
        must(mem.change([], row["record_id"], row["version"], "No longer wanted"))


class Turned(Bench):
    def record(self):
        return home() / "tools/shop/csv-rows.json"

    def withdraw(self):
        (row,) = kept.notes("shop", "csv-rows")
        must(mem.change([], row["record_id"], row["version"], "No longer wanted"))

    def run_it(self):
        out = kept.use("csv-rows", ["x.csv"])
        self.assertEqual((out["passed"], out["output"]), (True, "2"))
        return out

    def assert_off(self):
        with self.assertRaises(Stop) as said:
            kept.use("csv-rows", ["x.csv"])
        why = str(said.exception)
        for part in ("withdrawn", str(self.record()), "tool keep csv-rows", "tool drop csv-rows"):
            self.assertIn(part, why)

    def test_a_withdrawn_note_turns_the_tool_off(self):
        self.keep()
        self.assertNotIn("memory", self.run_it())
        self.withdraw()
        listed = kept.listing()
        self.assertEqual(listed["tools"], [])
        self.assertEqual([r["name"] for r in listed["withdrawn"]], ["csv-rows"])
        self.assertNotIn("use", listed["withdrawn"][0])
        self.assertNotIn("tools", ways.how("count the rows of a csv"))
        self.assertNotIn("your_tools", start.start())
        self.assert_off()
        self.cli("tool", "use", "csv-rows", "--", "x.csv", rc=2)

    def test_a_withdrawn_tool_cannot_check_a_delivery(self):
        self.keep()
        self.assertEqual(kept.get("csv-rows", "shop")["name"], "csv-rows")
        self.withdraw()
        # A check of a task takes its tool from here.
        with self.assertRaisesRegex(Stop, "withdrawn"):
            kept.get("csv-rows", "shop")

    def test_it_is_off_before_anything_lists_it_and_stays_off_without_memory(self):
        self.keep()
        self.withdraw()
        self.assert_off()
        with patch("s2.transport.invoke", **AWAY):
            self.assert_off()

    def test_the_script_stays_and_only_a_yes_brings_it_back(self):
        self.keep()
        self.withdraw()
        self.assert_off()
        kept.listing()
        ways.how("count the rows of a csv")
        mem.flush()
        self.assertEqual(kept.notes("shop", "csv-rows"), [])
        self.assertEqual(kept.show("csv-rows")["script"], ROWS)
        self.assertEqual(self.keep()["in_memory"], "saved")
        self.assertNotIn("memory", self.run_it())
        self.withdraw()
        self.assert_off()
        kept.drop("csv-rows", "Gone for good")
        self.assertFalse(self.record().exists())
        self.assertEqual(self.keep()["in_memory"], "saved")
        # Kept again, another profile can still recover it.
        self.record().unlink()
        kept.recover("csv-rows", kept.recover("csv-rows")["digest"])
        self.assertNotIn("memory", self.run_it())

    def test_an_edition_replaced_before_can_be_kept_again(self):
        self.keep()
        self.keep(ROWS + "print('two')\n")
        self.assertEqual(self.keep()["in_memory"], "saved")
        self.assertNotIn("memory", self.run_it())

    def test_a_memory_that_does_not_answer_leaves_it_working(self):
        self.keep()
        with patch("s2.transport.invoke", **AWAY):
            self.assertIn("did not answer", self.run_it()["memory"])
            self.assertIn("tools", ways.how("count the rows of a csv"))

    def test_a_note_that_waits_leaves_it_working(self):
        with patch("s2.transport.invoke", **AWAY):
            self.keep()
        self.assertIn("waiting", self.run_it()["memory"])
        mem.flush()
        self.assertNotIn("memory", self.run_it())

    def test_a_note_delivered_later_and_then_withdrawn_turns_it_off(self):
        with patch("s2.transport.invoke", **AWAY):
            self.keep()
        mem.flush()
        self.withdraw()
        self.assert_off()

    def test_an_older_note_left_alive_does_not_keep_a_withdrawn_edition_on(self):
        self.keep()
        with patch("s2.transport.invoke", **AWAY):
            self.keep(ROWS + "print('two')\n")
        # Delivered later, the second edition did not replace the first: both notes are alive.
        mem.flush()
        new, _ = kept.notes("shop", "csv-rows")
        self.assertEqual(kept.use("csv-rows", ["x.csv"])["output"], "2\ntwo")
        must(mem.change([], new["record_id"], new["version"], "No longer wanted"))
        self.assertEqual(kept.listing()["tools"], [])
        self.assert_off()

    def assert_one_note_that_turns_it_off(self):
        mem.flush()
        self.assertEqual(len(kept.notes("shop", "csv-rows")), 1)
        self.assertNotIn("memory", self.run_it())
        self.withdraw()
        self.assert_off()

    def test_kept_again_once_the_memory_answers_it_leaves_one_note(self):
        with patch("s2.transport.invoke", **AWAY):
            self.keep()
        self.assertEqual(self.keep()["in_memory"], "saved")
        self.assert_one_note_that_turns_it_off()

    def test_kept_twice_while_the_memory_is_silent_it_leaves_one_note(self):
        with patch("s2.transport.invoke", **AWAY):
            self.keep()
            self.assertEqual(self.keep()["in_memory"], "waiting")
        self.assert_one_note_that_turns_it_off()

    def test_an_older_note_of_the_same_script_does_not_keep_it_on_or_offer_it(self):
        self.keep()
        record = self.record()
        # Kept from another profile, which does not know of the first note.
        record.unlink()
        with patch("s2.transport.invoke", **AWAY):
            self.keep()
        # Delivered later, the second note did not replace the first: both are alive.
        mem.flush()
        new, _ = kept.notes("shop", "csv-rows")
        must(mem.change([], new["record_id"], new["version"], "No longer wanted"))
        listed = kept.listing()
        self.assertEqual(listed["tools"], [])
        self.assertNotIn("in_memory", listed)
        self.assert_off()
        # A note made after the withdrawn one, as another profile would, is offered.
        gone = record.read_bytes()
        record.unlink()
        self.keep(ROWS + "print('two')\n")
        record.write_bytes(gone)
        self.assertEqual([r["name"] for r in kept.listing()["in_memory"]], ["csv-rows"])

    def test_a_tool_dropped_while_its_note_waits_does_not_reach_the_memory(self):
        with patch("s2.transport.invoke", **AWAY):
            self.keep()
            self.keep(ident="csv-lines")
            self.assertEqual(kept.drop("csv-rows", "Not wanted")["dropped"], "csv-rows")
        mem.flush()
        self.assertEqual(kept.notes("shop", "csv-rows"), [])
        self.assertEqual(len(kept.notes("shop", "csv-lines")), 1)

    def assert_delivered(self):
        with patch("s2.transport.invoke", **AWAY):
            self.assertEqual(self.keep()["in_memory"], "waiting")
        self.assertNotIn("refused", mem.flush())
        self.assertEqual(len(kept.notes("shop", "csv-rows")), 1)
        self.assertNotIn("memory", self.run_it())

    def test_kept_again_while_the_memory_is_silent_its_note_still_arrives(self):
        self.keep()
        self.withdraw()
        # Nothing has asked the memory since, so this profile does not know of the withdrawal.
        self.assert_delivered()
        # Dropping withdraws the note and leaves nothing here to tell.
        kept.drop("csv-rows", "For now")
        self.assert_delivered()

    def test_the_way_back_it_says_works_for_a_tool_with_a_sample(self):
        (self.repo / "my x.csv").write_text("a,b\n1,2\n")
        self.keep(sample=["my x.csv"])
        self.withdraw()
        with self.assertRaises(Stop) as said:
            kept.use("csv-rows", ["x.csv"])
        advised = re.search(r"\./savia (tool keep .+?)\. To remove it", str(said.exception))
        file = str(self.root / "script")
        self.cli(*(file if word == "FILE" else word for word in shlex.split(advised[1])))
        self.assertNotIn("memory", self.run_it())

    def older(self):
        self.keep()
        rec = read(self.record())
        rec.pop("note", None)
        save(self.record(), rec)

    def test_an_older_tool_whose_note_is_not_known_keeps_working(self):
        self.older()
        self.withdraw()
        self.assertIn("kept before", self.run_it()["memory"])

    def test_an_older_tool_finds_its_note_while_it_is_there(self):
        self.older()
        self.assertNotIn("memory", self.run_it())
        self.withdraw()
        self.assert_off()

    def test_a_newer_edition_does_not_turn_off_the_updated_tool(self):
        self.keep()
        old = self.record().read_bytes()
        self.keep(ROWS + "print('two')\n")
        out = kept.use("csv-rows", ["x.csv"])
        self.assertEqual((out["output"], "memory" in out), ("2\ntwo", False))
        new = self.record().read_bytes()
        # Another profile, which still has the old edition.
        self.record().write_bytes(old)
        self.assertIn("tool recover csv-rows", self.run_it()["memory"])
        self.assertIn("tool recover csv-rows", kept.listing()["tools"][0]["memory"])
        kept.recover("csv-rows", kept.recover("csv-rows")["digest"])
        self.assertNotIn("memory", kept.use("csv-rows", ["x.csv"]))
        # And once the newer note is withdrawn, the updated profile stops too.
        self.record().write_bytes(new)
        self.withdraw()
        self.assert_off()

    def kept_as(self, silent, ident, text=TWO, **kw):
        if not silent:
            return self.keep(text, ident, **kw)
        with patch("s2.transport.invoke", **AWAY):
            return self.keep(text, ident, **kw)

    def test_no_sequence_brings_back_a_withdrawn_note_or_leaves_two(self):
        rows = itertools.product((False, True), (False, True), (False, True), ("before", "after"))
        for n, (previous, first, second, withdrawn) in enumerate(rows):
            ident = f"rows-{n}"
            row = {"previous": previous, "silent": (first, second), "withdrawn": withdrawn}
            with self.subTest(**row):
                if previous:
                    self.keep(ident=ident)
                self.kept_as(first, ident)
                self.kept_as(second, ident)
                if withdrawn == "after":
                    mem.flush()
                    self.assertEqual(len(alive(ident, TWO)), 1)
                seen = alive(ident, TWO)
                forget(seen)
                mem.flush()
                self.assertEqual(queued(), [])
                if seen:
                    self.assertEqual(alive(ident, TWO), [])
                    with self.assertRaisesRegex(Stop, "withdrawn"):
                        kept.use(ident, ["x.csv"])
                else:
                    # Not there yet when the person looked: nothing was withdrawn, nothing is lost.
                    self.assertEqual(len(alive(ident, TWO)), 1)
                    self.assertEqual(kept.use(ident, ["x.csv"])["output"], "2\ntwo")

    def test_going_back_to_an_edition_neither_brings_it_back_nor_leaves_two(self):
        rows = itertools.product((False, True), (False, True), ("before", "after"))
        for n, (first, back, withdrawn) in enumerate(rows):
            ident = f"back-{n}"
            with self.subTest(silent=(first, True, back), withdrawn=withdrawn):
                self.kept_as(first, ident, ROWS)
                self.kept_as(True, ident)
                self.kept_as(back, ident, ROWS)
                if withdrawn == "after":
                    mem.flush()
                    self.assertEqual(len(kept.notes("shop", ident)), 1)
                    self.assertEqual(len(alive(ident, ROWS)), 1)
                seen = alive(ident, ROWS)
                forget(seen)
                mem.flush()
                self.assertEqual(queued(), [])
                if seen:
                    self.assertEqual(kept.notes("shop", ident), [])
                    with self.assertRaisesRegex(Stop, "withdrawn"):
                        kept.use(ident, ["x.csv"])
                else:
                    self.assertEqual(len(kept.notes("shop", ident)), 1)
                    self.assertEqual(kept.use(ident, ["x.csv"])["output"], "2")

    def test_going_back_after_the_other_edition_arrived_sends_the_note_again(self):
        self.keep()
        self.kept_as(True, "csv-rows")
        # Delivered: the memory now holds the second edition, newer than the first.
        mem.flush()
        self.assertEqual(self.kept_as(True, "csv-rows", ROWS)["in_memory"], "waiting")
        mem.flush()
        self.assertEqual(kept.recover("csv-rows")["script_without_authority"], ROWS)

    def assert_nothing_comes_back(self, ident, script):
        mem.flush()
        self.assertEqual(queued(), [])
        self.assertEqual(alive(ident, script), [])
        with self.assertRaisesRegex(Stop, "withdrawn"):
            kept.use(ident, ["x.csv"])

    def test_a_withdrawal_stops_what_waits_also_after_a_delivery_between_keeps(self):
        rows = itertools.product((False, True), (False, True), (False, True))
        for n, (first, second, delivered) in enumerate(rows):
            ident = f"between-{n}"
            with self.subTest(silent=(first, second), delivered_between=delivered):
                self.kept_as(first, ident, ROWS)
                self.kept_as(second, ident)
                if delivered:
                    mem.flush()
                self.kept_as(True, ident, ROWS)
                seen = alive(ident, ROWS)
                forget(kept.notes("shop", ident))
                if seen:
                    self.assert_nothing_comes_back(ident, ROWS)
                else:
                    # No note of this script to withdraw yet: it arrives and the tool works.
                    mem.flush()
                    self.assertEqual(len(alive(ident, ROWS)), 1)
                    self.assertEqual(kept.use(ident, ["x.csv"])["output"], "2")

    def test_a_withdrawal_stops_other_words_of_the_same_script(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        forget(kept.notes("shop", "csv-rows"))
        self.assert_nothing_comes_back("csv-rows", ROWS)

    def test_withdrawing_says_where_the_waiting_note_is(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        (row,) = kept.notes("shop", "csv-rows")
        out = must(mem.change([], row["record_id"], row["version"], "No longer wanted"))
        (aside,) = (home() / mem.OUTBOX).glob("*.withdrawn")
        self.assertIn(str(aside), out["set_aside"])
        command = shlex.split(out["set_aside"].split("To delete: ", 1)[1])
        self.assertEqual(command, ["rm", "--", str(aside)])

    def test_a_withdrawal_confirmed_on_a_second_try_stops_what_waits(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        (row,) = kept.notes("shop", "csv-rows")
        gone = ([], row["record_id"], row["version"], "No longer wanted")
        real = ct.invoke

        def answer_lost(cfg, op, args):
            out = real(cfg, op, args)
            if op == "batch":
                raise Stop("Cortex · the answer was lost")
            return out

        asked = mem.change(*gone)
        with patch("s2.transport.invoke", side_effect=answer_lost), self.assertRaises(Stop):
            must(asked)
        self.assert_nothing_comes_back("csv-rows", ROWS)

    def cut_withdrawal(self, step):
        """The person withdraws the note of the tool and Savia2 dies at that step."""
        (row,) = kept.notes("shop", "csv-rows")
        asked = mem.change([], row["record_id"], row["version"], "No longer wanted")
        with (
            patch(f"s2.kept.{step}", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            must(asked)
        self.assertEqual(kept.notes("shop", "csv-rows"), [])

    def test_a_withdrawal_cut_before_it_stops_what_waits_is_finished_later(self):
        for step in ("cancel", "link", "move_aside"):
            with self.subTest(step):
                self.keep()
                self.kept_as(True, "csv-rows", ROWS, does="Other words")
                self.cut_withdrawal(step)
                self.assert_nothing_comes_back("csv-rows", ROWS)
                # Once finished, it does not touch what is kept afterwards.
                self.assertEqual(self.keep()["in_memory"], "saved")
                self.assertNotIn("memory", self.run_it())
                kept.drop("csv-rows", "Next round")

    def test_asking_again_for_a_withdrawal_that_was_cut_finishes_it(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        self.cut_withdrawal("cancel")
        entries = [read(p) for p in queued()]
        (entry,) = [e for e in entries if e.get("operation") == "withdraw"]
        out = mem.deliver(entry)
        self.assertTrue(out["already_recorded"])
        (aside,) = (home() / mem.OUTBOX).glob("*.withdrawn")
        self.assertIn(str(aside), out["set_aside"])
        self.assertNotIn("set_aside", mem.deliver(entry))
        self.assert_nothing_comes_back("csv-rows", ROWS)

    def test_a_withdrawal_that_was_cut_keeps_what_was_kept_since(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        self.cut_withdrawal("cancel")
        self.assertEqual(self.kept_as(True, "csv-rows", ROWS)["in_memory"], "waiting")
        mem.flush()
        self.assertEqual(queued(), [])
        self.assertEqual(len(alive("csv-rows", ROWS)), 1)
        self.assertNotIn("memory", self.run_it())

    def correct(self, text):
        (row,) = kept.notes("shop", "csv-rows")
        new = {"text": text(row["text"]), "source": "test"}
        return mem.change([new], row["record_id"], row["version"], "By hand")

    def test_correcting_the_note_by_hand_stops_what_waits(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        out = must(self.correct(lambda text: "Rows are counted by hand"))
        (aside,) = (home() / mem.OUTBOX).glob("*.withdrawn")
        self.assertIn(str(aside), out["set_aside"])
        self.assert_nothing_comes_back("csv-rows", ROWS)

    def test_correcting_only_its_words_by_hand_leaves_one_note_and_the_tool(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        must(self.correct(lambda text: text.replace("Count data rows", "Count the rows")))
        mem.flush()
        self.assertEqual(queued(), [])
        (row,) = alive("csv-rows", ROWS)
        self.assertIn("Count the rows", row["text"])
        self.assertNotIn("memory", self.run_it())
        self.withdraw()
        self.assert_off()

    def test_a_correction_that_waits_goes_before_the_note_it_stops(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        asked = self.correct(lambda text: "Rows are counted by hand")
        with patch("s2.transport.invoke", **AWAY):
            self.assertTrue(yes(asked)["queued"])
        self.assert_nothing_comes_back("csv-rows", ROWS)

    def cut_correction(self, step, text):
        """The person corrects the note of the tool by hand and Savia2 dies at that step, once the
        memory has already taken the correction.
        """
        real = ct.invoke

        def answer_lost(cfg, op, args):
            out = real(cfg, op, args)
            if op == "batch":
                raise KeyboardInterrupt
            return out

        asked = self.correct(text)
        how = {"side_effect": answer_lost if step == "transport.invoke" else KeyboardInterrupt}
        with patch(f"s2.{step}", **how), self.assertRaises(KeyboardInterrupt):
            must(asked)

    def corrected(self, words):
        (row,) = mem.search(words)["references"]
        return row["record_id"], row["version"]

    CUTS = ("transport.invoke", "memory.check", "kept.cancel")

    def test_a_cut_correction_stops_what_waits_also_if_its_note_changes_again(self):
        rows = itertools.product(self.CUTS, ("withdrawn", "corrected"))
        for n, (step, change) in enumerate(rows):
            # Other words each time: Cortex does not take back a withdrawn text.
            first, second = f"Rows are counted by hand {n}", f"Counted by eye {n}"
            with self.subTest(cut=step, then=change):
                self.keep()
                self.kept_as(True, "csv-rows", ROWS, does="Other words")
                self.cut_correction(step, lambda text, first=first: first)
                notes = [{"text": second, "source": "test"}] if change == "corrected" else []
                must(mem.change(notes, *self.corrected(first), "Changed"))
                self.assertIn("refused", mem.flush())
                self.assert_nothing_comes_back("csv-rows", ROWS)
                # The refused one goes back to the person, and nothing is left half done.
                (told,) = proposals.pending()["proposals"]
                proposals.reject(told["id"])
                # What is kept afterwards is not touched.
                self.assertEqual(self.keep()["in_memory"], "saved")
                self.assertNotIn("memory", self.run_it())
                kept.drop("csv-rows", "Next round")

    def test_a_cut_correction_of_its_words_leaves_the_tool_with_the_last_note(self):
        for step in self.CUTS:
            with self.subTest(cut=step):
                self.keep()
                self.kept_as(True, "csv-rows", ROWS, does="Other words")
                self.cut_correction(step, lambda text: text.replace("Count data", "Count the"))
                must(self.correct(lambda text: text.replace("Count the", "Count all the")))
                mem.flush()
                (row,) = alive("csv-rows", ROWS)
                self.assertIn("Count all the rows", row["text"])
                self.assertNotIn("memory", self.run_it())
                self.withdraw()
                self.assert_off()
                proposals.reject([r["id"] for r in proposals.pending()["proposals"]])
                kept.drop("csv-rows", "Next round")

    def test_a_withdrawal_cut_before_it_is_verified_keeps_what_was_kept_since(self):
        self.keep()
        self.kept_as(True, "csv-rows", ROWS, does="Other words")
        (row,) = kept.notes("shop", "csv-rows")
        asked = mem.change([], row["record_id"], row["version"], "No longer wanted")
        with (
            patch("s2.memory.check", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            must(asked)
        self.assertEqual(self.kept_as(True, "csv-rows", ROWS)["in_memory"], "waiting")
        mem.flush()
        self.assertEqual(queued(), [])
        self.assertEqual(len(alive("csv-rows", ROWS)), 1)
        self.assertNotIn("memory", self.run_it())

    def test_asking_for_the_same_withdrawal_again_keeps_what_was_kept_since(self):
        self.keep()
        (row,) = kept.notes("shop", "csv-rows")
        gone = ([], row["record_id"], row["version"], "No longer wanted")
        done = mem.change(*gone)
        (asked,) = done["proposals"]
        entry = {**proposals.find(asked["id"]), "approved": asked["digest"]}
        must(done)
        self.kept_as(True, "csv-rows", ROWS)
        (waits,) = queued()
        self.assertTrue(mem.deliver(entry)["already_recorded"])
        self.assertEqual(queued(), [waits])

    def test_withdrawing_another_script_or_tool_leaves_what_waits(self):
        self.keep()
        self.keep(ident="csv-lines")
        self.kept_as(True, "csv-rows", TWO)
        (waits,) = queued()
        for ident in ("csv-rows", "csv-lines"):
            (row,) = kept.notes("shop", ident)
            out = must(mem.change([], row["record_id"], row["version"], "No longer wanted"))
            self.assertNotIn("set_aside", out)
        self.assertEqual(queued(), [waits])
        self.assertEqual(kept.use("csv-rows", ["x.csv"])["output"], "2\ntwo")

    def test_keeping_says_where_the_replaced_waiting_note_is(self):
        self.kept_as(True, "csv-rows")
        out = self.kept_as(True, "csv-rows", ROWS)
        (aside,) = (home() / mem.OUTBOX).glob("*.replaced")
        self.assertIn(str(aside), out["set_aside"])
        command = shlex.split(out["set_aside"].split("To delete: ", 1)[1])
        self.assertEqual(command, ["rm", "--", str(aside)])

    def test_a_card_that_says_other_words_of_the_same_script_stops_waiting(self):
        self.kept_as(True, "csv-rows", does="Count rows")
        self.assertEqual(self.keep(TWO)["in_memory"], "saved")
        mem.flush()
        self.assertEqual(len(alive("csv-rows", TWO)), 1)

    def test_a_save_that_is_not_confirmed_loses_nothing(self):
        real = ct.invoke

        def no_writing(cfg, op, args):
            if op == "batch":
                raise Stop("away")
            return real(cfg, op, args)

        self.keep()
        self.kept_as(True, "csv-rows")
        (first,) = queued()
        with patch("s2.transport.invoke", side_effect=no_writing):
            self.assertEqual(self.keep(TWO)["in_memory"], "waiting")
        self.assertIn(first, queued())
        mem.flush()
        self.assertEqual(len(alive("csv-rows", TWO)), 1)

    def test_dropping_says_where_the_waiting_note_is_and_how_to_delete_it(self):
        self.kept_as(True, "csv-rows")
        out = kept.drop("csv-rows", "Not wanted")
        (aside,) = (home() / mem.OUTBOX).glob("*.dropped")
        self.assertIn(str(aside), out["set_aside"])
        command = shlex.split(out["set_aside"].split("To delete: ", 1)[1])
        self.assertEqual(command, ["rm", "--", str(aside)])

    def test_dropping_while_the_note_is_being_delivered_finishes(self):
        self.kept_as(True, "csv-rows")
        (path,) = queued()
        # Another session saved it and is about to take it out of the outbox.
        mem.deliver(read(path))
        rename = Path.rename

        def gone(source, target):
            source.unlink()
            return rename(source, target)

        with patch.object(Path, "rename", gone):
            out = kept.drop("csv-rows", "Not wanted")
        self.assertEqual(out, {"dropped": "csv-rows"})
        self.assertEqual(kept.notes("shop", "csv-rows"), [])


class Folder(Turned):
    def test_a_note_that_is_not_there_leaves_it_working(self):
        self.keep()
        shutil.rmtree(self.root / "dome/savia2")
        self.assertIn("not in the memory", self.run_it()["memory"])


@needs_node
class Cortex(Turned):
    def choose(self):
        setup.answer("memory", "own")

    def test_the_rehearsal_refuses_a_cortex_that_answers_with_other_codes(self):
        answered = ct.fail
        self.assertTrue(contracts.cortex(ct.ENGINE))
        for code in ("NOT_FOUND", "WITHDRAWN_BEFORE"):

            def renamed(raw, code=code):
                answered("UNAVAILABLE" if raw == code else raw)

            with self.subTest(code=code), patch("s2.transport.fail", renamed):
                self.assertRaises(Stop, contracts.cortex, ct.ENGINE)


del Turned

if __name__ == "__main__":
    unittest.main()
