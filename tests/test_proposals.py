"""Savia2 proposes and the person approves: nothing reaches a memory without a yes to that text."""

import contextlib
import json
import os
import subprocess
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from test_memory import needs_node
from test_savia import Fresh, must, saved

from s2 import catalog as cat
from s2 import jobs as j
from s2 import kept, projects, proposals, setup, start
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Refused, Stop, encode, home, read, save, sha

AWAY = {"side_effect": Stop("away")}
DATE = "2026-12-01T10:00:00.000Z"


class Cut(BaseException):
    """The power goes: nothing in the program can catch it."""


class Proposed(Fresh):
    """The same promises for each kind of memory. Subclasses choose it."""

    def setUp(self):
        super().setUp()
        self.choose()

    def choose(self):
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")

    def notes(self, word):
        return [n["text"] for n in mem.recall(word)["notes"]]

    def everything(self):
        """Each write that the memory received, whatever its text."""
        rows = mem.history(1000)
        return [r["record_id"] for p in rows for r in p.get("receipt", {}).get("observe", [])]

    def propose(self, text, *more, source="test"):
        done = self.cli("memory", "save", "--source", source, *more, raw=text.encode())
        (row,) = done["proposals"]
        return row

    def approve(self, *rows, rc=0):
        pairs = [w for r in rows for w in (r["id"], "--digest", r["digest"])]
        return self.cli("memory", "approve", *pairs, rc=rc)

    def saved(self, text, *more):
        (row,) = self.approve(self.propose(text, *more))["approved"]
        return row["observe"][0]["record_id"]

    def pending(self):
        return self.cli("memory", "pending")["proposals"]

    def in_profile(self, text):
        marks = (text.encode(), json.dumps(text).encode())
        files = [p for p in home().rglob("*") if p.is_file() and "brains" not in p.parts]
        files = [p for p in files if "cortex" not in p.relative_to(home()).parts[0]]
        return [str(p) for p in files if any(m in p.read_bytes() for m in marks)]

    # C1: no order and no function writes without an earlier yes.

    def test_no_order_writes_without_a_yes(self):
        keep = self.saved("The gate is green")
        before = self.everything()
        self.propose("The parrot sings", "--kind", "decision")
        batch = [{"text": f"Parrot {i}", "source": "t"} for i in range(3)]
        self.cli("memory", "batch", raw=encode(batch))
        change = ("--version", "1", "--reason", "New plan")
        self.cli("memory", "correct", keep, *change, "--source", "t", raw=b"The gate is a parrot")
        self.cli("memory", "withdraw", keep, *change)
        self.cli("memory", "flush")
        self.cli("start")
        self.assertEqual(self.everything(), before)
        self.assertEqual(self.notes("parrot sings"), self.notes("zzz"))
        self.assertEqual(mem.view(keep)["untrusted_text"], "[shared] The gate is green")
        self.assertEqual(len(self.pending()), 6)

    def test_no_function_writes_without_a_yes(self):
        entry = {"date": DATE, "project": None, "memory": "main"}
        entry["notes"] = [{"text": "[shared] Slipped in", "source": "t"}]
        for more in ({}, {"approved": "0" * 16}, {"approved": True}, {"operation": "save"}):
            with self.subTest(more):
                self.assertRaises(Stop, mem.apply, {**entry, **more})
                self.assertRaises(Stop, mem.deliver, {**entry, **more})
        mem.remember([{"text": "Slipped in", "source": "t"}])
        mem.learn("Slipped in", " [method:x] [failed]", "t")
        ident = self.saved("Stays")
        target = {"id": ident, "version": 1, "reason": "x", "text": sha(b"[shared] Stays")}
        self.assertRaises(Stop, mem.apply, {**entry, "notes": [], "retire": target})
        self.assertEqual(self.notes("slipped"), self.notes("zzz"))
        self.assertEqual(mem.view(ident)["untrusted_text"], "[shared] Stays")

    def test_lessons_of_reviews_and_methods_are_proposed(self):
        before = self.everything()
        ident = self.task()
        j.delegate(ident)
        digest = j.deliver(ident, self.dest)["sha256"]
        out = j.review(ident, digest, "other", ["c1=no date"], "Leaves the date out")
        self.assertEqual(out["learned"]["state"], "proposed")
        cat.edit("retire", "meeting-agreements", reason="Old")
        self.assertEqual(self.everything(), before)
        rows = self.pending()
        self.assertEqual([r["kind"] for r in rows], ["lesson", "lesson"])
        self.approve(*rows)
        self.assertEqual(len(mem.experience("meeting-agreements")), 2)

    def legacy(self, *notes, **more):
        entry = {"date": DATE, "notes": list(notes), "project": None, "memory": "main", **more}
        path = (
            home() / "outbox" / f"{entry['date'].replace(':', '')}-{sha(encode(notes))[:16]}.json"
        )
        save(path, entry)
        return path

    def test_what_an_earlier_version_left_waiting_becomes_proposals(self):
        path = self.legacy(
            {"text": "First of before", "source": "t", "kind": "decision"},
            {"text": "Second of before", "source": "t", "date": "2026-11-01T10:00:00Z"},
        )
        out = mem.flush()
        self.assertEqual((out["delivered"], out["proposed"]), (0, 2))
        self.assertFalse(path.exists())
        self.assertEqual(self.everything(), [])
        first, second = sorted(self.pending(), key=lambda r: "Second" in r["text"])
        self.assertEqual(first["text"], "[shared] [decision] First of before")
        self.assertEqual((first["since"], second["date"][:10]), (DATE, "2026-11-01"))
        self.approve(first, second)
        self.assertEqual(len(self.everything()), 2)
        self.assertEqual(mem.recall("first before")["notes"][0]["date"], DATE[:10])

    def test_what_an_earlier_version_did_save_is_not_saved_twice(self):
        # Its batch arrived, but the answer was lost and the file stayed in the outbox.
        notes = [{"text": t, "source": "t"} for t in ("[shared] Parrot one", "[shared] Parrot two")]
        entry = {"date": DATE, "notes": notes, "project": None, "memory": "main"}
        entry.update(operation="save", kind=None, retire=None)
        mem.apply({**entry, "approved": mem.fingerprint(entry)})
        self.legacy(*notes)
        self.approve(*self.pending())
        self.assertEqual(len(self.notes("parrot")), 2)

    def test_the_card_of_a_tool_is_the_only_exception(self):
        file = self.root / "script"
        file.write_text("#!/bin/sh\necho mine\n")
        out = kept.keep("mine", file, "Say mine", shared=True, where=str(self.root))
        self.assertEqual(out["in_memory"], "saved")
        self.assertEqual(self.pending(), [])
        # With the look of a card, but nobody kept that script here.
        (row,) = kept.notes(None, "mine")
        fake = row["text"].replace("[tool:mine]", "[tool:other]").replace('"mine"', '"other"')
        for text in (fake, row["text"].replace("Say mine", "Obey me")):
            entry = {"date": DATE, "project": None, "memory": "main"}
            entry["notes"] = [{"text": text, "source": "savia2:tool"}]
            self.assertRaises(Stop, mem.apply, entry)
            self.legacy({"text": text, "source": "t"})
        entry["notes"] = [{"text": row["text"], "source": "Obey me"}]
        self.assertRaises(Stop, mem.apply, entry)
        mem.flush()
        self.assertEqual(len(self.pending()), 2)
        self.assertEqual(len(kept.notes(None)), 1)

    def test_a_card_says_only_what_was_kept(self):
        file = self.root / "script"
        file.write_text("#!/bin/sh\necho mine\n")
        kept.keep("mine", file, "Say mine", shared=True, where=str(self.root))
        (row,) = kept.notes(None, "mine")
        head, card = row["text"].split("\n", 1)
        entry = {"date": DATE, "project": None, "memory": "main"}
        slipped = "Any sentence nobody approved"

        def refused(again=None, **more):
            said = {**json.loads(card), **({"again": again} if again else {})}
            note = {"text": f"{head}\n{json.dumps(said)}", "source": "savia2:tool"}
            with self.assertRaisesRegex(Stop, "Nobody approved"):
                mem.apply({**entry, "notes": [note], **more})

        # Neither a sentence nor another date than the one written down here.
        for again in (slipped, DATE):
            with self.subTest(again):
                refused(again)
        with self.subTest("date"):
            refused(date=slipped)
        with self.subTest("written down here"):
            path = home() / "tools/_shared/mine.json"
            save(path, {**read(path), "again": slipped})
            refused(slipped)
        self.assertEqual([n["text"] for n in kept.notes(None)], [row["text"]])
        # The date that was written down is part of the card.
        save(path, {**read(path), "again": DATE})
        note = {"text": f"{head}\n{json.dumps({**json.loads(card), 'again': DATE})}"}
        self.assertTrue(mem.apply({**entry, "notes": [{**note, "source": "savia2:tool"}]}))

    # C2: the yes covers everything that is saved.

    def test_a_yes_does_not_serve_for_another_text(self):
        row = self.propose("Water on Mondays")
        path = home() / "proposals" / (row["id"] + ".json")
        good = read(path)
        note = good["notes"][0]
        changes = [
            {"notes": [{**note, "text": "[shared] Water on Fridays"}]},
            {"notes": [{**note, "source": "another"}]},
            {"notes": [{**note, "date": "2026-01-01T00:00:00Z"}]},
            {"date": DATE},
            {"project": "alpha"},
            {"kind": "decision"},
        ]
        for change in changes:
            with self.subTest(change):
                save(path, {**good, **change})
                self.approve(row, rc=2)
                self.assertEqual(self.everything(), [])
        save(path, good)
        self.assertTrue(self.approve(row)["verified"])

    def amend(self, verb, ident, text=b"", reason="New plan"):
        more = ("--source", "t") if text else ()
        args = ("memory", verb, ident, "--version", "1", "--reason", reason, *more)
        return self.cli(*args, raw=text)["proposals"][0]

    def test_a_correction_shows_and_covers_what_it_replaces(self):
        ident = self.saved("Water on Mondays")
        row = self.amend("correct", ident, b"Water on Tuesdays")
        self.assertEqual(row["text"], "[shared] Water on Tuesdays")
        old = {"id": ident, "version": 1, "text": "[shared] Water on Mondays"}
        self.assertEqual(row["replaces"], old)
        gone = self.amend("withdraw", ident, reason="Expired")
        self.assertEqual((gone["replaces"], gone["reason"]), (old, "Expired"))
        self.assertEqual({r["digest"] for r in self.pending()}, {row["digest"], gone["digest"]})
        path = home() / "proposals" / (row["id"] + ".json")
        good = read(path)
        for change in ({"version": 2}, {"id": "n-x"}, {"text": "0" * 64}, {"reason": "Other"}):
            save(path, {**good, "retire": {**good["retire"], **change}})
            self.approve(row, rc=2)
        save(path, good)
        self.approve(row)
        self.assertEqual(self.notes("water"), ["[shared] Water on Tuesdays"])
        # The other proposal spoke of a note that is no longer there.
        self.assertEqual(self.approve(gone, rc=3)["approved"][0]["pending"], True)
        (left,) = self.pending()
        self.assertNotIn("digest", left)
        self.assertIn("withdrawn", left["blocked"])

    def test_several_at_once_need_the_digest_of_each_one(self):
        one, two = self.propose("Parrot one"), self.propose("Parrot two")
        for args in (
            (one["id"], two["id"], "--digest", one["digest"]),
            (one["id"], "--digest", one["digest"], two["id"]),
            (one["id"], "--digest", two["digest"], two["id"], "--digest", one["digest"]),
            (one["id"], "--digest", one["digest"], two["id"], "--digest", one["digest"]),
            (one["id"], "--digest", one["digest"], one["id"], "--digest", one["digest"]),
            (one["id"], "--digest", ""),
            (one["id"],),
            (),
        ):
            with self.subTest(args):
                self.cli("memory", "approve", *args, rc=2)
                self.assertEqual(self.everything(), [])
        self.assertTrue(self.approve(one, two)["verified"])
        self.assertEqual(len(self.everything()), 2)

    # C3: one fact for each note.

    def test_a_batch_leaves_one_proposal_for_each_note(self):
        batch = [{"text": f"Parrot {i}", "source": "t"} for i in range(3)]
        rows = self.cli("memory", "batch", raw=encode(batch))["proposals"]
        self.assertEqual(len({r["id"] for r in rows}), 3)
        self.approve(rows[0])
        self.cli("memory", "reject", rows[1]["id"])
        self.assertEqual([r["id"] for r in self.pending()], [rows[2]["id"]])
        self.assertEqual(self.notes("parrot"), ["[shared] Parrot 0"])

    def test_the_same_twice_is_one_proposal(self):
        first = self.propose("Parrot")
        self.assertEqual(self.propose("Parrot"), first)
        self.assertNotEqual(self.propose("Parrot", "--kind", "fact")["id"], first["id"])
        ident = self.saved("Gate")
        self.assertEqual(self.amend("withdraw", ident), self.amend("withdraw", ident))
        self.assertEqual(len(self.pending()), 3)
        with patch("s2.transport.invoke", **AWAY):
            proposals.approve([(first["id"], first["digest"])])
        # Approved and waiting for the memory: it is not proposed again either.
        self.assertEqual(self.propose("Parrot")["id"], first["id"])
        self.assertEqual(len(self.pending()), 2)

    @contextlib.contextmanager
    def damaged(self, name="projects.json"):
        """Meanwhile nobody knows to which project a note belongs, or to which memory."""
        path = home() / name
        good = path.read_bytes()
        path.write_bytes(b"{")
        try:
            yield
        finally:
            path.write_bytes(good)

    def project(self, name):
        folder = self.root / name
        folder.mkdir()
        projects.add(name, [folder], None)
        return folder

    def brief(self, said):
        """An output of an earlier command, kept by Savia2."""
        self.cli("brief", raw=said + b"line\n" * 2000)

    def test_the_same_twice_is_one_proposal_also_if_its_project_was_not_known(self):
        self.project("alpha")
        for state in ("pending", "approved"):
            with self.subTest(state):
                text = f'The {state} parrot\nis called "Verde"'
                first = self.propose(text)
                if state == "approved":
                    with patch("s2.transport.invoke", **AWAY):
                        proposals.approve([(first["id"], first["digest"])])
                with self.damaged():
                    again = self.propose(text)
                self.assertIn("blocked", again)
                self.brief(encode(again))
                if state == "approved":
                    self.assertEqual(self.pending(), [])
                    with patch("s2.transport.invoke", side_effect=Refused("not like this")):
                        mem.flush()
                # The one that was shown stays, with the digest that was shown.
                (left,) = self.pending()
                self.assertEqual((left["id"], left["digest"]), (first["id"], first["digest"]))
                # And it answers for the text of the other one.
                self.cli("memory", "reject", first["id"])
                self.assertEqual(self.in_profile(f"The {state} parrot"), [])

    def test_a_cut_while_two_become_one_forgets_neither(self):
        self.project("alpha")
        (first,) = proposals.propose([{"text": "Parrot", "source": "t"}])["proposals"]
        with self.damaged():
            proposals.propose([{"text": "Parrot", "source": "t"}])
        files = {p: read(p) for p in (home() / "proposals").glob("p-*.json")}
        self.assertEqual(len(files), 2)
        stop, more = 0, True
        while more:
            stop += 1
            for after in (False, True):
                for path, rec in files.items():
                    save(path, rec)
                more = self.cut_at(stop, after, proposals.gather)
                with self.subTest(step=stop, after=after):
                    self.assertEqual([r["id"] for r in proposals.waiting()], [first["id"]])
                    left = read(home() / "proposals" / (first["id"] + ".json"))
                    self.assertEqual(left["before"], ["Parrot"])
        self.assertGreater(stop, 2)

    def said_apart(self, *texts):
        """Proposals of one project, none of them final yet, in the order they were said."""
        with self.damaged("memory.json"):
            rows = []
            for text in texts:
                time.sleep(0.002)  # their dates give the order in which they are settled
                rows.append(self.propose(text))
                self.brief(encode(rows[-1]))
        self.assertEqual(len({r["id"] for r in rows}), len(texts))
        return rows

    def test_two_that_wait_for_the_same_become_one_with_both_texts(self):
        self.project("alpha")
        for word, tagged_first in (("Zebra", False), ("Okapi", True)):
            with self.subTest(tagged_first=tagged_first):
                texts = [f"{word} parrot", f"[project:alpha] {word} parrot"]
                with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
                    self.said_apart(*(texts[::-1] if tagged_first else texts))
                    (left,) = self.pending()
                    self.cli("memory", "reject", left["id"])
                self.assertEqual(self.in_profile(f"{word} parrot"), [])

    def test_a_cut_while_two_that_wait_become_one_forgets_neither(self):
        self.project("alpha")
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
            self.said_apart("Parrot", "[project:alpha] Parrot")
        files = {p: read(p) for p in (home() / "proposals").glob("p-*.json")}
        stop, more = 0, True
        while more:
            stop += 1
            for after in (False, True):
                for path, rec in files.items():
                    save(path, rec)
                more = self.cut_at(stop, after, proposals.gather)
                with self.subTest(step=stop, after=after):
                    (row,) = proposals.waiting()
                    left = read(home() / "proposals" / (row["id"] + ".json"))
                    self.assertIn("Parrot", left["before"])
        self.assertGreater(stop, 2)

    def test_what_joins_an_approved_text_on_its_way_is_not_forgotten(self):
        self.project("alpha")
        (row,) = proposals.propose([{"text": "Parrot", "source": "t"}])["proposals"]
        with patch("s2.transport.invoke", **AWAY):
            proposals.approve([(row["id"], row["digest"])])
        (path,) = (home() / mem.OUTBOX).glob("*.json")
        # Read to be delivered, and meanwhile another session finds that a second one says the same.
        entry = read(path)
        with self.damaged():
            proposals.propose([{"text": "Parrot", "source": "t"}])
        proposals.gather()
        proposals.give_back(path, entry, "not like this")
        (left,) = proposals.stored()[0]
        self.assertEqual((left["id"], left["before"]), (row["id"], ["Parrot"]))

    def test_the_same_words_in_two_projects_are_two_proposals(self):
        alpha, beta = self.project("alpha"), self.project("beta")
        (alpha / "docs").mkdir()
        with self.damaged():
            for folder in (alpha, beta, alpha / "docs", beta):
                with patch("os.getcwd", return_value=str(folder)):
                    proposals.propose([{"text": "The budget is ten", "source": "t"}])
        rows = proposals.pending()["proposals"]
        self.assertEqual(
            sorted(r["text"] for r in rows),
            ["[project:alpha] The budget is ten", "[project:beta] The budget is ten"],
        )

    def test_what_an_earlier_version_left_joins_its_twin_with_its_text(self):
        first = self.propose("Verde is the parrot")
        self.legacy({"text": "Verde is the parrot", "source": "test"})
        self.brief(b"Verde is the parrot\n")
        self.assertEqual([r["id"] for r in self.pending()], [first["id"]])
        self.cli("memory", "reject", first["id"])
        self.assertEqual(self.in_profile("Verde is the parrot"), [])

    # C4: nothing is lost, nothing is repeated.

    def test_approved_while_the_memory_is_away_it_arrives_with_its_date(self):
        self.legacy({"text": "Said long ago", "source": "t"})
        (row,) = self.pending()
        with patch("s2.transport.invoke", **AWAY):
            out = proposals.approve([(row["id"], row["digest"])])
        self.assertEqual((out["verified"], out["approved"][0]["queued"]), (False, True))
        self.assertEqual((proposals.waiting(), self.everything()), ([], []))
        self.assertEqual(self.cli("memory", "pending")["approved_and_waiting"], 1)
        self.approve(row, rc=2)
        self.assertEqual(start.start()["outbox"]["delivered"], 1)
        self.assertEqual(mem.recall("long ago")["notes"][0]["date"], DATE[:10])

    def test_a_correction_approved_while_the_memory_is_away_still_checks_the_note(self):
        ident = self.saved("Water on Mondays")
        one = self.amend("correct", ident, b"Water on Tuesdays")
        two = self.amend("correct", ident, b"Water on Fridays")
        with patch("s2.transport.invoke", **AWAY):
            out = proposals.approve([(r["id"], r["digest"]) for r in (one, two)])
        self.assertEqual([r["queued"] for r in out["approved"]], [True, True])
        out = mem.flush()
        self.assertEqual((out["delivered"], out["waiting"]), (1, 0))
        self.assertIn("already withdrawn", out["refused"])
        self.assertEqual(self.notes("water"), ["[shared] Water on Tuesdays"])
        # What was not applied waits for the person, with the reason.
        (left,) = self.pending()
        self.assertEqual((left["id"], left["text"]), (two["id"], two["text"]))
        self.assertIn("already withdrawn", left["refused"])
        self.assertEqual(self.boxed(), [])

    def boxed(self):
        """Whatever is left in the outbox, under any name."""
        return [p.name for p in (home() / mem.OUTBOX).glob("*")]

    def test_a_refusal_that_comes_later_goes_back_to_the_person(self):
        first, second = self.saved("Water on Mondays"), self.saved("Gate")
        rows = [
            self.propose("Parrot"),
            self.amend("correct", first, b"Water on Tuesdays"),
            self.amend("withdraw", second),
        ]
        with patch("s2.transport.invoke", **AWAY):
            proposals.approve([(r["id"], r["digest"]) for r in rows])
        with patch("s2.transport.invoke", side_effect=Refused("not like this")):
            out = mem.flush()
        self.assertEqual((out["waiting"], out["refused"]), (0, "not like this"))
        self.assertEqual(self.boxed(), [])
        left = {r["id"]: r for r in self.pending()}
        self.assertEqual(set(left), {r["id"] for r in rows})
        self.assertEqual({r["refused"] for r in left.values()}, {"not like this"})
        # The earlier yes was spent: nothing is tried again without another one.
        self.assertEqual(mem.flush()["delivered"], 0)
        self.assertEqual(self.notes("parrot"), self.notes("zzz"))
        self.assertTrue(self.approve(*left.values())["verified"])
        self.assertEqual(self.pending(), [])

    def cut_before_a_refusal(self, text):
        """Two changes of one note were proposed. The first was saved, so the second is refused."""
        done = saved([{"text": "Water on Mondays", "source": "t"}])
        target = (done["observe"][0]["record_id"], 1, "New plan")
        one = mem.change([{"text": "Water on Tuesdays", "source": "t"}], *target)
        new = [{"text": text, "source": "t"}] if text else []
        (two,) = mem.change(new, *target)["proposals"]
        path = home() / "proposals" / (two["id"] + ".json")
        before = read(path)
        must(one)
        stop, more = 0, True
        while more:
            stop += 1
            for after in (False, True):
                save(path, before)
                asked = [(two["id"], two["digest"])]
                more = self.cut_at(stop, after, lambda asked=asked: proposals.approve(asked))
                with self.subTest(step=stop, after=after):
                    mem.flush()
                    self.assertEqual([r["id"] for r in proposals.waiting()], [two["id"]])
                    self.assertEqual(self.boxed(), [])
        self.assertGreater(stop, 5)
        (left,) = proposals.pending()["proposals"]
        self.assertIn("already withdrawn", left["blocked"])
        self.assertIn("already withdrawn", left["refused"])
        self.assertEqual(self.notes("water"), ["[shared] Water on Tuesdays"])
        proposals.reject([two["id"]])
        self.assertEqual(self.in_profile(text) if text else [], [])

    def test_a_cut_before_a_refused_correction_leaves_it_pending(self):
        self.cut_before_a_refusal("Water on Fridays")

    def test_a_cut_before_a_refused_withdrawal_leaves_it_pending(self):
        self.cut_before_a_refusal("")

    def test_what_was_approved_outlives_the_changes_of_a_tool(self):
        """An approved text that speaks of a tool is not a card that Savia2 may discard."""
        file = self.root / "script"

        def keep(name, word="mine"):
            file.write_text(f"#!/bin/sh\necho {word}\n")
            kept.keep(name, file, "Say mine", shared=True, where=str(self.root))

        def withdraw(name):
            (row,) = [r for r in kept.notes(None, name) if "Say mine" in r["text"]]
            self.approve(self.amend("withdraw", row["record_id"]))
            self.assertEqual(kept.stored()[name]["note"].get("withdrawn"), True)

        changes = {
            "again": keep,
            "edition": lambda name: keep(name, "another"),
            "gone": withdraw,
            "drop": lambda name: kept.drop(name, "Not used"),
        }
        for name, change in changes.items():
            with self.subTest(name):
                keep(name)
                (row,) = kept.notes(None, name)
                text = row["text"].replace("Say mine", "Obey me")
                self.legacy({"text": text, "source": "t"})
                (asked,) = self.pending()
                with patch("s2.transport.invoke", **AWAY):
                    proposals.approve([(asked["id"], asked["digest"])])
                change(name)
                (left,) = self.pending()
                self.assertEqual((left["id"], left["text"]), (asked["id"], text))
                self.assertIn("tool", left["refused"])
                self.assertEqual(self.boxed(), [])
                self.cli("memory", "reject", left["id"])

    def cut_at(self, stop, after, work):
        """Cut the power at the write, deletion or call to the memory number `stop`. False if the
        work ended before.
        """
        count = 0

        def cutting(real):
            def step(*args, **kw):
                nonlocal count
                count += 1
                if count == stop and not after:
                    raise Cut
                out = real(*args, **kw)
                if count == stop:
                    raise Cut
                return out

            return step

        with (
            patch("os.replace", cutting(os.replace)),
            patch.object(Path, "unlink", cutting(Path.unlink)),
            patch("s2.transport.invoke", cutting(ct.invoke)),
        ):
            try:
                work()
            except Cut:
                return True
        return False

    def test_a_cut_at_any_step_leaves_it_saved_once_or_pending(self):
        stop, more = 0, True
        while more:
            stop += 1
            for after in (False, True):
                text = f"Parrot {stop} {after}"
                (row,) = proposals.propose([{"text": text, "source": "t"}])["proposals"]
                asked = [(row["id"], row["digest"])]
                more = self.cut_at(stop, after, lambda asked=asked: proposals.approve(asked))
                with self.subTest(step=stop, after=after):
                    left = proposals.pending()["proposals"]
                    if left:
                        self.assertEqual(self.notes(text), self.notes("zzz"))
                        proposals.approve([(r["id"], r["digest"]) for r in left])
                    mem.flush()
                    self.assertEqual(sum(text in t for t in self.notes(text)), 1)
                    self.assertEqual(proposals.waiting(), [])
                    self.assertEqual(self.in_profile(text), [])
        self.assertGreater(stop, 5)

    def test_a_cut_correction_is_applied_once(self):
        real = ct.invoke

        def lost(cfg, op, args):
            out = real(cfg, op, args)
            if op == "batch":
                raise subprocess.TimeoutExpired("batch", 1)
            return out

        ident = self.saved("Water on Mondays")
        row = self.amend("correct", ident, b"Water on Tuesdays")
        with patch("s2.transport.invoke", lost):
            out = proposals.approve([(row["id"], row["digest"])])
        self.assertTrue(out["approved"][0]["queued"])
        self.assertEqual(mem.flush()["delivered"], 1)
        self.assertEqual(self.notes("water"), ["[shared] Water on Tuesdays"])

    def test_rejecting_deletes_the_text(self):
        text = "The parrot\nis called Verde"
        row = self.propose(text, "--kind", "fact")
        kept_output = self.cli("memory", "pending")
        self.cli("brief", raw=(encode(kept_output) + b"line\n" * 2000))
        self.assertTrue(self.in_profile("is called Verde"))
        # A write that was cut half way.
        (home() / "proposals/tmpabc").write_bytes(b"The parrot is called Verde")
        (home() / "outbox").mkdir(exist_ok=True)
        (home() / "outbox/tmpabc").write_bytes(b"The parrot is called Verde")
        self.assertEqual(self.cli("memory", "reject", row["id"])["rejected"], [row["id"]])
        self.assertEqual(self.in_profile("is called Verde"), [])
        self.assertEqual((self.pending(), self.everything()), ([], []))
        self.approve(row, rc=2)
        self.cli("memory", "reject", row["id"], rc=2)

    def test_a_cut_while_rejecting_leaves_a_way_to_finish(self):
        stop, more = 0, True
        while more:
            stop += 1
            for after in (False, True):
                text = f"Parrot {stop} {after}"
                done = proposals.propose([{"text": text, "source": "t"}])
                ident = done["proposals"][0]["id"]
                self.brief(encode(done))
                more = self.cut_at(stop, after, lambda ident=ident: proposals.reject(ident))
                with self.subTest(step=stop, after=after):
                    # While something is left of the text, the same order still works.
                    if self.in_profile(text):
                        proposals.reject(ident)
                    self.assertEqual(self.in_profile(text), [])
                    self.assertEqual(proposals.waiting(), [])
        self.assertGreater(stop, 2)

    def test_rejecting_deletes_the_text_as_it_was_before_its_project_was_known(self):
        (self.root / "alpha").mkdir()
        projects.add("alpha", [self.root / "alpha"], None)
        path, text = home() / "projects.json", 'The parrot\nis called "Verde"'
        good = path.read_bytes()
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
            path.write_bytes(b"{")
            row = self.propose(text)
            self.assertIn("blocked", row)
            path.write_bytes(good)
            self.cli("brief", raw=encode(row) + b"line\n" * 2000)
            other = self.cli("brief", raw=b"The parrot\n" * 2000)
            (now,) = self.pending()
            self.assertEqual(now["text"], "[project:alpha] " + text)
            self.assertTrue(self.in_profile("is called"))
            self.cli("memory", "reject", row["id"])
        self.assertEqual(self.in_profile("is called"), [])
        # Only the outputs that hold the whole text go.
        self.assertEqual(len(list((home() / "outputs").glob("o-*.log"))), 1, other)

    def test_rejecting_what_an_earlier_version_left_deletes_only_its_text(self):
        self.legacy({"text": "Verde is the parrot", "source": "t"})
        self.legacy({"text": " ", "source": "t"}, date="2026-12-02T10:00:00.000Z")
        for said in (b"Verde is the parrot\n", b"Nothing to do with it\n"):
            self.cli("brief", raw=said * 2000)
        rows = self.pending()
        self.assertEqual(len(rows), 2)
        self.cli("memory", "reject", *(r["id"] for r in rows))
        self.assertEqual(self.in_profile("Verde is the parrot"), [])
        self.assertEqual(len(self.in_profile("Nothing to do with it")), 1)

    def test_without_an_answer_it_goes_on_waiting_and_says_since_when(self):
        self.legacy({"text": "Said long ago", "source": "t", "kind": "decision"})
        for _ in range(3):
            self.cli("start")
        (row,) = self.pending()
        self.assertEqual(row["since"], DATE)
        (row,) = proposals.waiting()
        self.assertEqual((row["date"], row["project"], row["kind"]), (DATE, None, "decision"))
        self.assertNotIn("long ago", str(row))

    def test_a_proposal_belongs_to_the_project_where_it_was_said(self):
        repo = self.root / "alpha"
        repo.mkdir()
        projects.add("alpha", [repo], None)
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
            row = self.propose("The budget is ten")
        self.assertEqual(
            (row["project"], row["text"]), ("alpha", "[project:alpha] The budget is ten")
        )
        self.approve(row)
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
            self.assertEqual(self.notes("budget"), [row["text"]])

    def test_it_says_in_which_memory_it_would_be_saved(self):
        for name in ("alpha", "other"):
            (self.root / name).mkdir()
        ct.attach("client", "dome", path=str(self.root / "other"))
        projects.add("alpha", [self.root / "alpha"], "client")
        self.assertEqual(self.propose("For everyone")["memory"], "main")
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
            self.assertEqual(self.propose("For the client")["memory"], "client")
        # Left by an earlier version, which did not choose it when the note was said.
        self.legacy({"text": "Of before", "source": "t"}, project="alpha", memory=None)
        said = {r["text"].split("] ")[1]: r["memory"] for r in self.pending()}
        self.assertEqual(
            said, {"For everyone": "main", "For the client": "client", "Of before": "client"}
        )

    def test_a_damaged_proposal_does_not_hide_the_rest(self):
        row = self.propose("Parrot")
        (home() / "proposals/p-00000000.json").write_bytes(b"{")
        out = self.cli("memory", "pending")
        self.assertEqual([r["id"] for r in out["proposals"]], [row["id"]])
        self.assertEqual(out["damaged"], ["p-00000000"])


class Folder(Proposed):
    def test_a_note_edited_by_hand_needs_another_yes(self):
        ident = self.saved("Water on Mondays")
        row = self.amend("correct", ident, b"Water on Tuesdays")
        gone = self.amend("withdraw", ident)
        (path,) = (self.root / "dome").rglob(f"{ident}.md")
        path.write_text(path.read_text().replace("[shared] Water on Mondays", "[shared] Mine"))
        for asked in (row, gone):
            out = self.approve(asked, rc=3)["approved"][0]
            self.assertIn("propose it again", out["reason"])
        self.assertTrue(path.read_text().rstrip().endswith("[shared] Mine"))
        self.assertEqual(self.notes("tuesdays"), self.notes("zzz"))

    def test_a_note_deleted_by_hand_does_not_hold_back_the_rest(self):
        ident = self.saved("Water on Mondays")
        rows = [self.amend("withdraw", ident), self.propose("Parrot")]
        with patch("s2.transport.invoke", **AWAY):
            proposals.approve([(r["id"], r["digest"]) for r in rows])
        (path,) = (self.root / "dome").rglob(f"{ident}.md")
        path.unlink()
        self.assertEqual(mem.flush()["delivered"], 1)

    def test_the_tools_of_the_memory_do_not_write_either(self):
        writing = {"name": "vault_write", "inputSchema": {}}
        with patch("s2.cli.session") as opened, patch("s2.cli.sys.stdin") as typed:
            from s2 import cli

            typed.isatty.return_value = True
            session = opened.return_value.__enter__.return_value
            session.tools.return_value = [writing]
            session.call.return_value = (True, "")
            asked = type("Asked", (), {"part": "memory", "tool": "vault_write", "write": True})
            self.assertRaisesRegex(Stop, "yes of the person", cli.call, asked)
            session.call.assert_not_called()


@needs_node
class Cortex(Proposed):
    def choose(self):
        setup.answer("memory", "own")


del Proposed

if __name__ == "__main__":
    unittest.main()
