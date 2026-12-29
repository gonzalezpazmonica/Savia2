"""The start says what it leaves out and does not hide what waits for a decision."""

import inspect
import io
import os
import shutil
import sys
import types
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from test_savia import Fresh, must, yes

from s2 import catalog as cat
from s2 import contracts, projects, setup, start
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Stop, encode, home, sha


class Counts(Fresh):
    """Over a folder of Markdown. The class below repeats it over Cortex."""

    def setUp(self):
        super().setUp()
        self.choose()

    def choose(self):
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")

    def save(self, text, **kw):
        return yes(mem.remember([{"text": text, "source": "test", **kw}]))

    def project(self, name):
        repo = self.root / name
        repo.mkdir(exist_ok=True)
        projects.add(name, [repo])
        return patch.dict(os.environ, {"SAVIA2_PROJECT": name})

    def many(self, texts, kind="decision", day=1):
        for i, text in enumerate(texts):
            self.save(text, kind=kind, date=f"2026-{day:02d}-{i % 28 + 1:02d}T10:00:00Z")

    def put(self, texts, kind="decision", year=2026):
        """Many notes, in batches, as another program would save them in the same memory."""
        rows = [
            {
                "text": f"[shared] [{kind}] {t}",
                "source": "test",
                "date": f"{year}-{i % 12 + 1:02d}-01T00:00:00Z",
            }
            for i, t in enumerate(texts)
        ]
        self.outside(rows)

    def outside(self, rows):
        cfg = ct.configuration()
        if ct.is_new(cfg):
            ct.init(cfg)
        for i in range(0, len(rows), 10):
            notes = [
                {**row, "idempotency_key": sha(encode(row))}
                for row in mem.normalize(rows[i : i + 10])
            ]
            now = {"observed_at": mem.instant()}
            notes = [{**n, **({} if n["observed_at"] else now)} for n in notes]
            body = {"schema_version": 1, "observe": notes, "retire": []}
            ids = [r["record_id"] for r in ct.invoke(cfg, "batch", body)[0]["observe"]]
        return ids

    def said(self):
        return start.start()["memory"]

    def test_counts_what_is_left_out(self):
        self.many([f"Rule number {i}" for i in range(6)])
        self.many(["Tea, not coffee"], kind="preference")
        for out in (self.said(), mem.recall()):
            shown = [n for n in out["notes"] if "[decision]" in n["text"]]
            row = out["counts"]["decision"]
            self.assertEqual((row["total"], row["omitted"]), (6, 6 - len(shown)))
            self.assertEqual(out["counts"]["preference"], {"total": 1, "omitted": 0})
            self.assertIn("memory recall", out["see_rest"])

    def test_the_rest_can_be_seen(self):
        self.many([f"Rule number {i}" for i in range(14)])
        out = mem.recall("[decision]")
        self.assertEqual(len({n["id"] for n in out["notes"]}), 14)
        self.assertEqual(out["counts"]["decision"], {"total": 14, "omitted": 0})

    def test_above_the_window_it_says_at_least(self):
        # A folder can be counted whole, so its figure stays exact.
        self.put([f"Numbered rule {i}" for i in range(60)])
        out = self.said()
        shown = sum("[decision]" in n["text"] for n in out["notes"])
        self.assertEqual(out["counts"]["decision"], {"total": 60, "omitted": 60 - shown})
        self.assertNotIn("older_notes", out)

    def test_old_norms_are_not_covered_by_new_ones(self):
        # Same shape and same number of old and new ones: taking the latest or the longest fails.
        self.put([f"Old norm {i:02d} of the house" for i in range(12)], year=2024)
        self.put([f"New norm {i:02d} of the house" for i in range(12)], year=2026)
        self.put([f"Old taste {i:02d}" for i in range(6)], kind="preference", year=2024)
        self.put([f"New taste {i:02d}" for i in range(6)], kind="preference", year=2026)
        for out in (self.said(), mem.recall()):
            texts = " ".join(n["text"] for n in out["notes"])
            for wanted in ("Old norm", "New norm", "Old taste", "New taste"):
                self.assertIn(wanted, texts)

    def test_every_kind_has_room_and_a_cut_note_says_so(self):
        for kind in mem.KINDS:
            self.put([f"{kind} old " + "x" * 400], kind=kind, year=2024)
            self.put([f"{kind} new " + "y" * 400], kind=kind, year=2026)
        notes = self.said()["notes"]
        for kind in mem.KINDS:
            self.assertEqual(sum(f"[{kind}]" in n["text"] for n in notes), 2, kind)
        for note in notes:
            self.assertTrue(note["more"])
            self.assertGreater(note["length"], 400)

    def test_notes_of_other_projects_are_only_mentioned(self):
        with self.project("alpha"):
            self.save("Alpha secret plan", kind="decision")
        with self.project("beta"):
            out = self.said()
            self.assertNotIn("lpha", str(out))
            self.assertIn("other projects", out["other_projects"])
        self.assertNotIn("lpha secret", str(self.said()))

    def refuse(self, text):
        with patch("s2.transport.invoke", side_effect=mem.Stop("away")):
            self.save(text)
        for path in (home() / mem.OUTBOX).glob("*.json"):
            path.rename(path.with_suffix(".refused"))

    def test_refused_and_damaged_notes_are_announced_without_their_text(self):
        self.refuse("Hidden words refused")
        (home() / mem.OUTBOX / "a.damaged").write_text("Hidden words damaged")
        out = start.start()
        waits = out["awaiting_decision"]
        self.assertEqual((waits["refused"], waits["damaged"]), (1, 1))
        self.assertIn(mem.OUTBOX, waits["see"])
        self.assertNotIn("Hidden words", str(out))

    def test_a_single_refusal_on_this_start_is_announced(self):
        with patch("s2.transport.invoke", side_effect=mem.Stop("away")):
            self.save("Turned down")
        with patch("s2.transport.invoke", side_effect=mem.Refused("no")):
            out = start.start()
        # What a person approved goes back to them. Only the card of a tool stays as refused.
        self.assertEqual(out["awaiting_decision"]["proposals"]["count"], 1)
        self.assertNotIn("Turned down", str(out))

    def test_proposals_are_counted_only_if_there_are_any(self):
        self.assertNotIn("awaiting_decision", start.start())
        rows = [
            {"number": 2, "date": "2026-12-20T00:00:00Z", "project": None, "kind": "fact"},
            {"number": 1, "date": "2026-12-03T00:00:00Z", "project": None, "kind": "fact"},
        ]
        with patch("s2.start.proposals", return_value=rows):
            waits = start.start()["awaiting_decision"]
        self.assertEqual(waits["proposals"], {"count": 2, "since": "2026-12-03"})

    def test_the_proposals_of_an_installed_module_are_counted(self):
        rows = [{"date": "2026-12-09T08:00:00Z"}, {"date": "2026-12-05T08:00:00Z"}]
        module = types.SimpleNamespace(waiting=lambda: rows)
        with patch.dict(sys.modules, {"s2.proposals": module}):
            waits = start.start()["awaiting_decision"]
        self.assertEqual(waits["proposals"], {"count": 2, "since": "2026-12-05"})

    def test_after_compacting_it_asks_to_propose(self):
        with redirect_stdout(io.StringIO()) as said:
            start.hook({"session_id": "one", "source": "compact"})
        last = said.getvalue().strip().splitlines()[-1]
        self.assertIn("propose", last)
        self.assertNotIn("save with ./savia memory save", last)

    def test_a_lesson_of_a_withdrawn_source_is_not_shown_as_valid(self):
        source = self.save("The minutes go on Mondays")["observe"][0]["record_id"]
        task = self.task(refs=[source])
        self.learned(task)
        self.assertIn("passed", cat.show("meeting-agreements")["experience"][0])
        must(mem.change([], source, 1, "Wrong"))
        past = cat.show("meeting-agreements")["experience"]
        self.assertIn("lost its source", past[0])
        self.assertNotIn("Summarise", str(past))

    def test_no_note_of_the_start_repeats_a_lesson_that_lost_its_source(self):
        source = self.save("The agenda goes on Fridays")["observe"][0]["record_id"]
        self.learned(self.task(refs=[source]))
        self.assertIn("Summarise", str(self.said()["notes"]))
        must(mem.change([], source, 1, "Wrong"))
        views = (
            self.said(),
            mem.recall(),
            mem.recall("[other]"),
            mem.recall("Summarise minutes"),
        )
        for out in views:
            self.assertNotIn("Summarise", str(out))
            [note] = out["notes"]
            # Its reference stays, so that it can be withdrawn.
            self.assertIn("lost its source", note["text"])
            self.assertTrue(note["id"])

    def test_withdrawing_the_lesson_removes_it(self):
        task = self.task()
        self.learned(task)
        lesson = mem.search("[method:meeting-agreements]")["references"][0]["record_id"]
        must(mem.change([], lesson, 1, "Wrong"))
        self.assertNotIn("experience", cat.show("meeting-agreements"))

    def learned(self, task):
        note = "[shared] [method:meeting-agreements] [passed] Summarise the minutes"
        must(mem.remember([{"text": note, "source": "savia2:" + task}]))

    def test_two_hundred_notes_stay_small(self):
        self.put([f"Norm {i} " + "w" * 200 for i in range(100)])
        self.put([f"Fact {i} " + "w" * 200 for i in range(100)], kind="fact")
        self.assertLess(len(encode(start.start())), 7000)


@unittest.skipUnless(start.probe(), "Node.js 22.16+ with SQLite FTS5 is needed")
class CountsOverCortex(Counts):
    def choose(self):
        setup.answer("memory", "own")

    def test_above_the_window_it_says_at_least(self):
        self.put([f"Numbered rule {i}" for i in range(60)])
        out = self.said()
        row = out["counts"]["decision"]
        shown = sum("[decision]" in n["text"] for n in out["notes"])
        self.assertEqual(row["total"], "at least 50")
        self.assertEqual(row["omitted"], f"at least {50 - shown}")

    def test_without_flags_per_search_a_full_window_still_says_at_least(self):
        # Through the MCP server only the records come back.
        self.put([f"Numbered rule {i}" for i in range(60)])
        real, stripped = ct.invoke, []

        def bare(cfg, op, args):
            data, warnings = real(cfg, op, args)
            if op == "recall":
                stripped.append(op)
                data = {"records": data["records"]}
            return data, warnings

        with patch("s2.transport.invoke", side_effect=bare):
            self.assertEqual(mem.recall()["counts"]["decision"]["total"], "at least 50")
        self.assertEqual(stripped, ["recall"])

    def test_exactly_the_window_is_exact(self):
        self.put([f"Numbered rule {i}" for i in range(50)])
        self.assertEqual(self.said()["counts"]["decision"]["total"], 50)

    def edition(self, old, new):
        """A copy of the built-in Cortex with one thing changed inside."""
        repo = self.root / "edition"
        shutil.copytree(ct.ENGINE, repo)
        store = repo / "src/store.ts"
        source = store.read_text()
        self.assertIn(old, source)
        store.write_text(source.replace(old, new))
        return repo

    def without_the_flag(self):
        return self.edition(", truncated: rows.length > limit};", "};")

    def test_an_edition_that_does_not_say_what_it_left_out_still_gives_memory(self):
        self.put([f"Numbered rule {i}" for i in range(60)])
        self.put(["Water the fern"], kind="fact")
        engine = {"repo": str(self.without_the_flag()), "mcp": False}
        with patch("s2.transport.engine", return_value=engine):
            out = self.said()
        self.assertEqual(out["state"], "available")
        # A full window may hide more. One that is not full does not.
        self.assertEqual(out["counts"]["decision"]["total"], "at least 50")
        self.assertEqual(out["counts"]["fact"]["total"], 1)

    def test_the_rehearsal_asks_whether_hits_were_left_out(self):
        self.assertFalse(contracts.cortex(ct.ENGINE)["mcp"])
        self.assertRaises(Stop, contracts.cortex, self.without_the_flag())

    def test_the_rehearsal_asks_for_the_window_of_the_start(self):
        repo = self.edition("integer(data.limit, 1, 50)", "integer(data.limit, 1, 20)")
        self.assertRaises(Stop, contracts.cortex, repo)

    def test_large_notes_do_not_leave_the_start_without_memory(self):
        # A hundred notes near the size limit, twice as long once escaped: over 12 MiB if read whole.
        big = "\\" * 64000
        self.put([f"Norm {i} {big}" for i in range(50)])
        self.put([f"Fact {i} {big}" for i in range(50)], kind="fact")
        out = self.said()
        self.assertEqual(out["state"], "available", out.get("reason"))
        for note in out["notes"]:
            self.assertLessEqual(len(note["text"]), 300)
            self.assertGreater(note["length"], 64000)

    def test_a_cut_note_keeps_whole_characters_and_its_length(self):
        text = "\U0001f33f" * 400
        self.put([text], kind="fact")
        for out in (self.said(), mem.recall(), mem.recall("[fact]")):
            note = out["notes"][0]
            whole = "[shared] [fact] " + text
            self.assertEqual(note["text"], whole[: len(note["text"])])
            self.assertEqual(note["length"], len(whole))

    def test_it_says_that_older_notes_may_be_neither_shown_nor_counted(self):
        self.put([f"Numbered rule {i}" for i in range(4)])
        self.assertNotIn("older_notes", self.said())
        self.put([f"Later rule {i}" for i in range(60)])
        for out in (self.said(), mem.recall(), mem.recall("[decision]")):
            self.assertIn("neither shown nor counted", out["older_notes"])
            self.assertIn("memory recall", out["older_notes"])

    def test_the_cut_is_asked_without_changing_the_transport(self):
        # s2/transport.py is outside this piece: the start asks its adapter for the cut itself.
        self.assertEqual(list(inspect.signature(ct.recall).parameters), ["cfg", "queries", "limit"])
        self.put(["Norm " + "w" * 400], kind="fact")
        real, asked = ct.invoke, []

        def spy(cfg, op, args):
            if op == "recall":
                asked.append(args.get("cut"))
            return real(cfg, op, args)

        with patch("s2.transport.invoke", side_effect=spy):
            self.said()
        self.assertEqual(asked, [300])

    def test_beyond_the_window_the_oldest_of_each_class_still_enter(self):
        self.put(["First norm of the house"], year=2024)
        self.put(["First taste of the house"], kind="preference", year=2024)
        self.outside([{"text": "[shared] First loose words", "source": "test"}])
        self.put([f"Later norm {i}" for i in range(60)])
        self.put([f"Later taste {i}" for i in range(60)], kind="preference")
        for out in (self.said(), mem.recall()):
            texts = " ".join(n["text"] for n in out["notes"])
            for wanted in ("First norm", "First taste", "First loose", "Later norm", "Later taste"):
                self.assertIn(wanted, texts)
            # What the window did not count is still not given as a total.
            self.assertTrue(str(out["counts"]["decision"]["total"]).startswith("at least"))
        self.assertIn("First norm", str(mem.recall("[decision]")["notes"]))
        self.assertIn("First loose", str(mem.recall("[other]")["notes"]))

    def test_old_notes_saved_later_do_not_cover_the_newest(self):
        # The window goes by when a note was saved, and the start by the date it speaks of.
        self.put(["Newest norm of the house"], year=2026)
        self.put([f"Imported norm {i}" for i in range(60)], year=2024)
        for out in (self.said(), mem.recall(), mem.recall("[decision]")):
            self.assertIn("Newest norm", out["notes"][0]["text"])

    def test_beyond_the_window_nothing_withdrawn_or_of_another_project_comes_back(self):
        with self.project("alpha"):
            self.save("Alpha secret plan", kind="decision", date="2020-01-01T00:00:00Z")
        old = [{"text": "[shared] [decision] Withdrawn norm", "source": "test"}]
        (gone,) = self.outside([{**old[0], "date": "2021-01-01T00:00:00Z"}])
        self.put([f"Later norm {i}" for i in range(60)])
        self.assertIn("Withdrawn norm", str(self.said()["notes"]))
        must(mem.change([], gone, 1, "Wrong"))
        with self.project("beta"):
            for out in (self.said(), mem.recall()):
                self.assertNotIn("Withdrawn norm", str(out))
                self.assertNotIn("lpha", str(out))
                self.assertIn("other projects", out["other_projects"])

    def without_the_whole(self):
        refusal = "if (this.readOnly) throw new CortexError('UNAVAILABLE');"
        return self.edition("case 'export': {", "case 'export': { " + refusal)

    def test_an_edition_that_cannot_be_read_whole_still_gives_memory_and_says_so(self):
        self.put(["First norm of the house"], year=2024)
        self.put([f"Later norm {i}" for i in range(60)])
        engine = {"repo": str(self.without_the_whole()), "mcp": False}
        with patch("s2.transport.engine", return_value=engine):
            out = self.said()
        self.assertEqual(out["state"], "available")
        self.assertNotIn("First norm", str(out["notes"]))
        self.assertIn("The oldest may be missing", out["older_notes"])
        self.assertNotIn("The oldest may be missing", self.said()["older_notes"])

    def test_what_is_left_out_of_a_long_class_is_never_given_as_nothing(self):
        self.put([f"Numbered rule {i}" for i in range(80)])
        out = mem.recall("[decision]")
        left = 80 - len(out["notes"])
        self.assertGreater(left, 0)
        row = {"total": "at least 80", "omitted": f"at least {left}"}
        self.assertEqual(out["counts"]["decision"], row)

    def test_notes_without_a_class_beyond_the_window_are_not_given_as_shown(self):
        # The search for them also finds the ones with a class, which fill the window.
        rows = [{"text": f"[shared] Loose words {i}", "source": "test"} for i in range(10)]
        self.outside(rows)
        self.put([f"Later rule {i}" for i in range(60)])
        out = self.said()
        left = 10 - sum("Loose words" in n["text"] for n in out["notes"])
        self.assertGreater(left, 0)
        row = {"total": "at least 10", "omitted": f"at least {left}"}
        self.assertEqual(out["counts"]["other"], row)

    def whole_fails(self, error):
        """What the start says when the reading in full fails with that error."""
        self.put([f"Numbered rule {i}" for i in range(60)])
        repo = self.edition(
            "case 'export': {", "case 'export': { if (this.readOnly) throw " + error
        )
        engine = {"repo": str(repo), "mcp": False}
        with patch("s2.transport.engine", return_value=engine):
            out = self.said()
        self.assertEqual(out["state"], "available")
        self.assertIn("The oldest may be missing", out["older_notes"])
        return out

    def test_a_failure_of_the_reading_in_full_is_not_silent(self):
        out = self.whole_fails("new CortexError('INVALID_RECORD');")
        self.assertIn("INVALID_RECORD", out["warning"])

    def test_an_unexpected_failure_of_the_reading_in_full_shows_no_detail(self):
        out = self.whole_fails("new Error('Hidden words');")
        self.assertIn("UNAVAILABLE", out["warning"])
        self.assertNotIn("Hidden words", str(out))

    def test_the_limit_of_an_export_is_not_a_failure(self):
        self.assertNotIn("warning", self.whole_fails("new CortexError('LIMIT_EXCEEDED');"))

    def test_the_rehearsal_asks_to_read_beyond_the_window(self):
        self.assertRaises(Stop, contracts.cortex, self.without_the_whole())

    def test_the_advice_for_older_notes_finds_them(self):
        # Words that many notes share find any of them, so the advice says which ones to use.
        self.put(["Water the fern beside the harbour window"], year=2024)
        self.put([f"Many {i:02d} end" for i in range(61)])
        self.assertIn("distinctive words", self.said()["older_notes"])
        self.assertIn("fern", mem.recall("fern harbour")["notes"][0]["text"])

    def test_no_empty_class_is_listed(self):
        self.put([f"Numbered rule {i}" for i in range(60)])
        out = self.said()
        self.assertEqual(list(out["counts"]), ["decision"])
        # A note without a class may still be further back, and that is still said.
        self.assertIn("older_notes", out)


if __name__ == "__main__":
    unittest.main()
