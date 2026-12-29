"""Kind and project as fields of a note, with a Cortex that offers them.

The built-in Cortex does not. Point SAVIA2_TEST_CORTEX at a copy of one that does to run the rest.
"""

import json
import os
import shutil
import unittest
from unittest.mock import patch

from test_memory import needs_node
from test_savia import Fresh, must, yes

from s2 import components, contracts, copies, projects, setup, start
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Stop, encode, home, sha

EDITION = os.environ.get("SAVIA2_TEST_CORTEX")
needs_fields = unittest.skipUnless(EDITION, "SAVIA2_TEST_CORTEX is not a Cortex with fields")
DATE = "2026-01-05T10:00:00.000Z"


class Projected(Fresh):
    def project(self, name):
        repo = self.root / name
        repo.mkdir(exist_ok=True)
        projects.add(name, [repo])
        return patch.dict(os.environ, {"SAVIA2_PROJECT": name})

    def save(self, text, **kw):
        return must(mem.remember([{"text": text, "source": "test", **kw}]))

    def outside(self, *rows):
        """As another program would save them in the same memory."""
        cfg = ct.configuration()
        if ct.is_new(cfg):
            ct.init(cfg)
        notes = [
            {"source_ref": "other", "observed_at": DATE, "idempotency_key": sha(encode(r)), **r}
            for r in rows
        ]
        body = {"schema_version": 1, "observe": notes, "retire": []}
        return [r["record_id"] for r in ct.invoke(cfg, "batch", body)[0]["observe"]]

    def record(self, done):
        return ct.records(ct.configuration(), [done["observe"][0]["record_id"]])[0][0]

    def texts(self, out=None):
        return [n["text"] for n in (out or start.start()["memory"])["notes"]]


class AsToday(Projected):
    """A folder of Markdown, as any memory without fields."""

    def setUp(self):
        super().setUp()
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")

    def test_the_label_stays_in_the_text(self):
        with self.project("kitchen"):
            done = self.save("We deploy on Mondays", kind="decision")
            self.assertEqual(
                self.record(done)["text"], "[project:kitchen] [decision] We deploy on Mondays"
            )
            out = start.start()["memory"]
            self.assertEqual(len(out["notes"]), 1)
            self.assertNotIn("labels_in_text", out)

    def test_both_versions_of_the_export_are_genuine(self):
        for version, good in ((1, False), (2, True), (3, True), (4, False)):
            data = {"schema_version": version, "watermark": "0:" + "0" * 64}
            data["sha256"] = sha(copies.dump(data))
            self.assertEqual(bool(copies.genuine(data)), good, version)


@needs_node
class Rehearsal(Fresh):
    def test_the_built_in_cortex_has_no_fields(self):
        self.assertIs(contracts.cortex(ct.ENGINE)["fields"], False)

    @needs_fields
    def test_the_rehearsal_finds_them(self):
        self.assertIs(contracts.cortex(EDITION)["fields"], True)


@needs_node
class AdoptedBefore(Projected):
    def test_an_edition_rehearsed_before_fields_is_told(self):
        setup.answer("memory", "own")
        copy = self.root / "edition"
        shutil.copytree(ct.ENGINE, copy)
        components.use("cortex", repo=str(copy))
        self.save("Said")
        self.assertNotIn("warning", start.start()["memory"])
        components.update_state(lambda d: d["in_use"]["cortex"].pop("fields"))
        self.assertIn("component use cortex", start.start()["memory"]["warning"])


@needs_node
@needs_fields
class Fields(Projected):
    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")
        components.use("cortex", repo=EDITION)

    # C1

    def test_a_new_note_is_clean_and_says_both_in_its_fields(self):
        with self.project("kitchen"):
            (row,) = mem.remember(
                [{"text": "We deploy on Mondays", "source": "test", "kind": "decision"}]
            )["proposals"]
            self.assertEqual(
                (row["text"], row["project"], row["kind"]),
                ("We deploy on Mondays", "kitchen", "decision"),
            )
            note = self.record(yes({"proposals": [row]}))
            self.assertEqual(
                (note["text"], note["project"], note["kind"]),
                ("We deploy on Mondays", "kitchen", "decision"),
            )

    def test_a_shared_note_has_no_project(self):
        with self.project("kitchen"):
            (row,) = mem.remember([{"text": "[shared] [lesson] Salt late", "source": "t"}])[
                "proposals"
            ]
            self.assertEqual(
                (row["text"], row["project"], row["kind"]), ("Salt late", None, "lesson")
            )
            note = self.record(yes({"proposals": [row]}))
            self.assertEqual((note["text"], note.get("project")), ("Salt late", None))

    def test_back_on_the_built_in_cortex_what_waited_is_saved_with_labels(self):
        with self.project("kitchen"):
            (row,) = mem.remember([{"text": "Said before", "source": "t"}])["proposals"]
            components.update_state(lambda d: d["in_use"]["cortex"].update(fields=False))
            note = self.record(yes({"proposals": [row]}))
            self.assertEqual(note["text"], "[project:kitchen] Said before")

    # C2

    def test_notes_of_other_programs_come_at_the_start(self):
        with self.project("garden"):
            pass
        with self.project("kitchen"):
            self.outside(
                {"text": "Ours by its field", "project": "kitchen", "kind": "decision"},
                {"text": "For everybody"},
                {"text": "Of the garden", "project": "garden"},
                {"text": "Of a project nobody registered", "project": "cellar"},
            )
            out = start.start()["memory"]
            self.assertEqual(sorted(self.texts(out)), ["For everybody", "Ours by its field"])
            self.assertIn("other_projects", out)
            self.assertEqual(out["counts"]["decision"], {"total": 1, "omitted": 0})
            self.assertEqual(self.texts(mem.recall("garden cellar")), self.texts(out))
            self.assertEqual(self.texts(mem.recall("everybody")), ["For everybody"])

    def test_without_a_project_only_the_shared_ones(self):
        self.outside({"text": "For everybody"}, {"text": "Of the garden", "project": "garden"})
        self.assertEqual(self.texts(), ["For everybody"])

    def test_every_page_is_read(self):
        with self.project("kitchen"):
            for start_ in range(0, 130, 10):
                self.outside(
                    *({"text": f"Rule {i}", "kind": "decision"} for i in range(start_, start_ + 10))
                )
            out = start.start()["memory"]
            self.assertEqual(out["counts"]["decision"]["total"], 130)

    # C3

    def test_old_notes_show_once_are_counted_and_move_only_with_a_yes(self):
        with self.project("garden"):
            pass
        with self.project("kitchen"):
            old = self.outside(
                {"text": "[project:kitchen] [decision] Tea, not coffee"},
                {"text": "[shared] Bread on Fridays"},
                {"text": "[project:garden] Water at dusk"},
                {"text": "Bread on Fridays"},
            )
            out = start.start()["memory"]
            self.assertEqual(len(out["notes"]), 2)
            self.assertEqual(sum("Bread" in t for t in self.texts(out)), 1)
            self.assertEqual(self.texts(mem.recall("bread Fridays")), ["Bread on Fridays"])
            self.assertEqual(out["labels_in_text"]["count"], 2)
            self.assertIn("[labels]", out["labels_in_text"]["next"])
            self.assertEqual(start.start()["memory"]["labels_in_text"]["count"], 2)
            rows = mem.recall("[labels]")["proposals"]
            self.assertEqual({r["operation"] for r in rows}, {"correct"})
            self.assertEqual(
                sorted((r["text"], r["project"], r["kind"]) for r in rows),
                [("Bread on Fridays", None, None), ("Tea, not coffee", "kitchen", "decision")],
            )
            self.assertEqual(mem.recall("[labels]")["proposals"], [])
            self.assertEqual(ct.records(ct.configuration(), old[:1])[0][0]["version"], 1)
            first = next(r for r in rows if r["kind"] == "decision")
            done = yes({"proposals": [first]})
            note = self.record(done)
            self.assertEqual(
                (note["text"], note["project"], note["observed_at"]),
                ("Tea, not coffee", "kitchen", DATE),
            )
            self.assertIsNone(ct.records(ct.configuration(), old[:1])[0][0]["text"])
            self.assertEqual(start.start()["memory"]["labels_in_text"]["count"], 1)

    def test_a_correction_keeps_the_project_and_the_kind(self):
        with self.project("kitchen"):
            (ident,) = self.outside({"text": "Lunch at one", "kind": "preference"})
            (row,) = mem.change([{"text": "Lunch at two", "source": "t"}], ident, 1, "later")[
                "proposals"
            ]
            self.assertEqual((row["project"], row["kind"]), (None, "preference"))

    # C4

    def test_a_withdrawn_phrase_stops_under_any_project_or_kind(self):
        with self.project("kitchen"):
            done = self.save("The safe is behind the clock", kind="fact")
            ident = done["observe"][0]["record_id"]
            yes(mem.change([], ident, 1, "wrong"))
        with self.project("garden"):
            for text, kind in (
                ("The safe is behind the clock", "decision"),
                ("[shared] The safe is behind the clock", None),
                ("[project:kitchen] The safe is behind the clock", None),
                ("[project:garden] The safe is behind the clock", None),
                ("[decision] The safe is behind the clock", None),
                ("[shared] [shared] The safe is behind the clock", None),
            ):
                self.stopped(text, kind)
            # Another label is content: it cannot choose the project.
            note = self.record(self.save("[project:kitchen] Never said before"))
            self.assertTrue(note["text"].startswith("[project:garden] "))

    def stopped(self, text, kind=None):
        out = yes(mem.remember([{"text": text, "source": "t", "kind": kind}]))
        self.assertFalse(out["verified"], text)
        self.assertIn("WITHDRAWN_BEFORE", out["reason"])

    def withdraw(self, ident):
        yes(mem.change([], ident, 1, "wrong"))

    def test_what_was_withdrawn_with_its_label_stays_withdrawn_with_fields(self):
        components.update_state(lambda d: d["in_use"].pop("cortex"))
        shutil.rmtree(home() / "cortex", ignore_errors=True)
        setup.answer("memory", "own")
        with self.project("kitchen"):
            done = self.save("The safe is behind the clock", kind="fact")
            self.withdraw(done["observe"][0]["record_id"])
            components.use("cortex", repo=EDITION)
            self.stopped("The safe is behind the clock", "fact")

    def test_an_old_note_withdrawn_with_fields_stays_withdrawn(self):
        with self.project("garden"):
            pass
        with self.project("kitchen"):
            (ident,) = self.outside(
                {"text": "[project:kitchen] [fact] The safe is behind the clock"}
            )
            self.withdraw(ident)
            self.stopped("The safe is behind the clock", "fact")
        with self.project("garden"):
            self.stopped("The safe is behind the clock", "lesson")
            self.assertEqual(self.texts(), [])

    def test_a_label_that_moved_does_not_withdraw_its_phrase(self):
        with self.project("kitchen"):
            self.outside({"text": "[project:kitchen] Tea, not coffee"})
            done = yes(mem.recall("[labels]"))
            ident = done["observe"][0]["record_id"]
            self.assertTrue(self.save("Tea, not coffee")["verified"])
        self.assertIsNotNone(ident)

    def test_an_edition_that_cannot_tell_what_was_withdrawn_gets_no_fields(self):
        copy = self.root / "edition"
        shutil.copytree(EDITION, copy, ignore=shutil.ignore_patterns(".git", "node_modules"))
        store = copy / "src/store.ts"
        code = store.read_text()
        self.assertIn("  withdrawnBefore(namespace", code)
        store.write_text(code.replace("  withdrawnBefore(namespace", "  heldBefore(namespace"))
        self.assertIs(contracts.fields(str(copy)), False)

    # H3

    def test_long_notes_that_differ_only_at_the_end_are_two(self):
        with self.project("kitchen"):
            same, long = "x" * 216, "y" * 350
            self.outside(
                {"text": same + "1", "kind": "decision"},
                {"text": same + "2", "kind": "decision"},
                {"text": long + "1", "kind": "lesson"},
                {"text": long + "2", "kind": "lesson"},
                {"text": "[shared] [fact] " + long},
                {"text": long, "kind": "fact"},
            )
            counts = start.start()["memory"]["counts"]
            self.assertEqual(counts["decision"]["total"], 2)
            self.assertEqual(counts["lesson"]["total"], 2)
            self.assertEqual(counts["fact"]["total"], 1)

    def test_a_caller_cannot_give_fields(self):
        with self.project("kitchen"):
            note = {"text": "x", "source": "t", "fields": {"project": "garden"}}
            self.assertRaises(Stop, mem.remember, [note])

    # Tools and lessons

    def test_a_tool_is_kept_recovered_and_turned_off(self):
        script = self.root / "hello.sh"
        script.write_text("#!/bin/sh\necho hello\n")
        with self.project("kitchen"):
            out = self.cli("tool", "keep", "hello", str(script), "--does", "Says hello")
            self.assertEqual(out["in_memory"], "saved")
            (row,) = ct.recall(ct.configuration(), [("search", "[tool:hello]")], 5)["records"]
            self.assertTrue(row["text"].startswith("[tool:hello] Says hello\n"))
            self.assertEqual(row["project"], "kitchen")
            self.assertNotIn("labels_in_text", start.start()["memory"])
            self.assertEqual(self.cli("tool", "list")["tools"][0]["name"], "hello")
            self.assertNotIn("memory", self.cli("tool", "list")["tools"][0])
            shutil.rmtree(home() / "tools")
            self.assertEqual(self.cli("tool", "list")["in_memory"][0]["name"], "hello")
            shown = self.cli("tool", "recover", "hello")
            self.cli("tool", "recover", "hello", "--digest", shown["digest"])
            self.assertEqual(
                len(ct.recall(ct.configuration(), [("search", "[tool:")], 5)["records"]), 1
            )
            yes(mem.change([], row["record_id"], 1, "no more"))
            self.assertIn("withdrawn", json.dumps(self.cli("tool", "list")))

    def test_a_lesson_of_a_method_is_recalled(self):
        with self.project("kitchen"):
            yes(mem.learn("Parrot failed here: loud", " [method:parrot] [failed]", "test"))
            self.assertIn("Parrot failed here", mem.experience("parrot")[0])
        with self.project("garden"):
            self.assertEqual(mem.experience("parrot"), ["[failed] in another project"])

    # C5

    def test_the_new_copy_is_taken_and_recovered(self):
        with self.project("kitchen"):
            done = self.save("Stays", kind="fact")
            made = mem.backup()
            self.assertEqual(made["records"], 1)
            (home() / "cortex/cortex.sqlite").write_bytes(b"x" * 8192)
            mem.restore()
            note = self.record(done)
            self.assertEqual((note["text"], note["project"]), ("Stays", "kitchen"))

    def test_a_copy_of_the_built_in_cortex_is_recovered(self):
        components.update_state(lambda d: d["in_use"].pop("cortex"))
        shutil.rmtree(home() / "cortex", ignore_errors=True)
        setup.answer("memory", "own")
        done = self.save("Older edition")
        made = mem.backup()
        components.use("cortex", repo=EDITION)
        (home() / "cortex/cortex.sqlite").write_bytes(b"x" * 8192)
        mem.restore(made["file"])
        self.assertEqual(self.record(done)["text"], "[shared] Older edition")


if __name__ == "__main__":
    unittest.main()
