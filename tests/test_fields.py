"""Kind and project as fields of a note, with a Cortex that offers them.

The built-in Cortex does not. Point SAVIA2_TEST_CORTEX at a copy of one that does to run the rest.
"""

import contextlib
import itertools
import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import test_savia
from test_memory import needs_node
from test_savia import Fresh, must, yes

from s2 import components, contracts, copies, projects, recall, setup, start
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Refused, Stop, encode, home, sha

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

    STACKED = (
        # (what was withdrawn, what is proposed, its class)
        ("[project:kitchen] [decision] [decision] {}", "[decision] {}", "decision"),
        ("[project:kitchen] [fact] [decision] {}", "[decision] {}", "fact"),
        ("[project:kitchen] [fact] [project:garden] {}", "{}", None),
        ("[shared] [shared] {}", "{}", None),
        ("[shared] [project:garden] {}", "{}", "fact"),
        ("[project:kitchen] [fact] [decision] {}", "{}", None),
        ("[project:kitchen]{}", "{}", "lesson"),
    )

    def stacked(self):
        """Each one saved and withdrawn, and then proposed."""
        rows = [
            (a, b, k, f"The key number {n} is blue") for n, (a, b, k) in enumerate(self.STACKED)
        ]
        with self.project("garden"), self.project("kitchen"):
            idents = self.outside(*({"text": a.format(body)} for a, _, _, body in rows))
            gone = [
                {
                    "record_id": i,
                    "expected_version": 1,
                    "reason": "wrong",
                    "idempotency_key": "gone" + i,
                }
                for i in idents
            ]
            body = {"schema_version": 1, "observe": [], "retire": gone}
            ct.invoke(ct.configuration(), "batch", body)
            for saved, proposed, kind, phrase in rows:
                with self.subTest(saved=saved, proposed=proposed):
                    self.stopped(proposed.format(phrase), kind)

    # What a person types in front of a phrase: more labels than the memory is asked about.
    TYPED = (
        "[project:garden] [shared] ",
        "[project:garden] [project:garden] ",
        "[decision] [fact] [lesson] ",
        "[project:garden][shared][fact][fact]",
    )

    def withdraw(self, ident):
        yes(mem.change([], ident, 1, "wrong"))

    def typed_and_withdrawn(self):
        """Each one proposed, approved and withdrawn, and then proposed without its labels."""
        with self.project("garden"), self.project("kitchen"):
            for n, typed in enumerate(self.TYPED):
                with self.subTest(typed=typed):
                    phrase = f"The key number {n} is blue"
                    done = self.save(typed + phrase, kind="fact")
                    self.withdraw(done["observe"][0]["record_id"])
                    self.stopped(phrase)
                    self.stopped(phrase.upper().replace(" ", "  "), "lesson")
                    self.assertEqual(self.texts(), [])
            self.assertTrue(self.save("The key number 9 is blue")["verified"])

    def stopped(self, text, kind=None):
        out = yes(mem.remember([{"text": text, "source": "t", "kind": kind}]))
        self.assertFalse(out["verified"], text)
        self.assertIn("WITHDRAWN_BEFORE", out["reason"])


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

    def test_an_export_is_genuine_by_its_seal_and_not_by_its_number(self):
        for version in (1, 2, 3, 4, 5, 99, "next"):
            data = {"schema_version": version, "watermark": "0:" + "0" * 64}
            data["sha256"] = sha(copies.dump(data))
            with self.subTest(version=version):
                self.assertTrue(copies.genuine(data))
                self.assertFalse(copies.genuine({**data, "records": []}), "the seal is another")
                self.assertFalse(copies.genuine({**data, "watermark": None}), "no mark")


class Forms(Projected):
    """Whatever Savia2 wrote for a phrase, withdrawn, the phrase is known again."""

    MARKS = ("[shared]", "[project:kitchen]", "[project:garden]")
    KINDS = ("[decision]", "[fact]")

    def typed(self, most):
        """What a person may write in front: up to `most` labels, with spaces or without."""
        labels = [*self.MARKS, *self.KINDS]
        yield ""
        for one, gap in itertools.product(labels, ("", " ")):
            yield one + gap
        for count in range(2, most + 1):
            for found in itertools.product(labels, repeat=count):
                for gaps in itertools.product(("", " "), repeat=count):
                    yield "".join(a + b for a, b in zip(found, gaps))

    def written(self, most=2):
        """(what was typed, its project, the text that was saved), as tag() writes it."""
        for typed, kind, project, fields in itertools.product(
            self.typed(most), (None, "decision", "fact"), (None, "kitchen", "garden"), (False, True)
        ):
            note = {"text": typed + "Salt late", "source": "t", "kind": kind}
            with patch.object(mem, "fields_in", return_value=fields):
                (row,) = mem.tag([note], project)
            yield note, project, row["text"]

    def held(self, item, withdrawn):
        def flat(text):
            return " ".join(text.split()).lower()

        def invoke(_cfg, _op, asked):
            if "withdrawn" not in asked:
                return {"records": []}, []
            texts = [flat(t + asked.get("rest", "")) for t in asked["withdrawn"]]
            return {"records": [], "withdrawn": [t == flat(withdrawn) for t in texts]}, []

        with patch.object(ct, "invoke", invoke):
            return mem.held({"kind": "own", "mcp": False, "dir": "synthetic", "scope": ""}, item)

    def missed(self, rows):
        return [saved for item, saved in rows if not self.held(item, saved)]

    def test_every_form_that_is_written_leaves_the_same_phrase(self):
        """What Savia2 withdraws is noted by its phrase, so no form of it is left out."""
        saved = {text for _, _, text in self.written(3)}
        self.assertGreater(len(saved), 5000)
        self.assertEqual({t for t in saved if mem.phrase(t) != mem.phrase("Salt late")}, set())
        self.assertNotEqual(mem.phrase("Salt early"), mem.phrase("Salt late"))

    def by_the_ledger(self):
        """The forms that the memory is asked about: another program may have withdrawn them, or a
        Savia2 that did not note phrases. Three labels that say for whom it is are not.
        """
        for note, project, text in self.written():
            marks = sum(note["text"].count(m) for m in self.MARKS)
            if marks < 2 or note["text"].startswith(("[shared]", f"[project:{project}]")):
                yield text

    def test_every_form_that_is_written_is_known_by_its_phrase(self):
        with self.project("garden"), self.project("kitchen"):
            saved = sorted(set(self.by_the_ledger()))
            self.assertGreater(len(saved), 200)
            clean = {"text": "Salt late", "project": "kitchen"}
            self.assertEqual(self.missed((clean, text) for text in saved), [])
            # And it is the phrase that is known, not any other.
            self.assertFalse(self.held({"text": "Salt early"}, saved[0]))

    def test_the_same_words_are_known_however_many_labels_they_have(self):
        with self.project("garden"), self.project("kitchen"):
            rows = []
            for typed in (
                "[decision] [fact] [lesson] ",
                "[project:garden] [shared] [fact] [fact] ",
            ):
                for kind in (None, "fact"):
                    note = {"text": typed + "Salt late", "source": "t", "kind": kind}
                    with patch.object(mem, "fields_in", return_value=False):
                        (row,) = mem.tag([note], "kitchen")
                    rows.append(({"text": note["text"], "project": "kitchen"}, row["text"]))
            self.assertEqual(self.missed(rows), [])


class Meanwhile(Projected):
    def test_a_long_note_withdrawn_between_two_readings_is_not_shown(self):
        """The start reads the notes cut, and then whole those that begin alike."""
        row = {"version": 1, "source_ref": "t", "observed_at": DATE, "recorded_at": DATE}
        rows = [
            {**row, "record_id": i, "text": "x" * 300, "length": 400, "kind": "fact"} for i in "ab"
        ]
        whole = [{**rows[0], "text": None}, {**rows[1], "text": "x" * 400}]
        with (
            patch.object(ct, "invoke", return_value=({"records": rows}, [])),
            patch.object(ct, "records", return_value=(whole, [])),
        ):
            found = recall.field_notes({}, "kitchen")[0]
        self.assertEqual([r["record_id"] for r in found["fact"]], ["b"])


@needs_node
class Rehearsal(Fresh):
    BUNDLE = "const bundle = {schema_version: 2, namespace, records,"

    def numbered(self, name, number, *changes):
        """The built-in Cortex with another number in its export, and the changes asked."""
        copy = self.root / name
        shutil.copytree(ct.ENGINE, copy)
        store = copy / "src/store.ts"
        code = store.read_text()
        renumbered = (
            (self.BUNDLE, self.BUNDLE.replace("2", str(number))),
            (
                "const version = data.schema_version;",
                f"const version = data.schema_version === {number} ? 2 : data.schema_version;",
            ),
            (
                "{schema_version: 2, namespace, records, record_hashes, withdrawals:",
                "{schema_version: data.schema_version as number, namespace, records, "
                "record_hashes, withdrawals:",
            ),
        )
        for old, new in (*changes, *renumbered):
            self.assertEqual(code.count(old), 1, old)
            code = code.replace(old, new)
        store.write_text(code)
        return copy

    def test_an_edition_with_an_unknown_number_that_behaves_well_is_adopted(self):
        self.assertIs(contracts.cortex(self.numbered("next", 99))["mcp"], False)

    def test_an_edition_whose_export_does_not_hold_is_refused_whatever_its_number(self):
        sealed = "const result = {...bundle, sha256: sha(bundle)};"
        marked = ", watermark: this.currentWatermark(namespace)};"
        broken = {
            "the export is incomplete": (marked, "};"),
            "the seal of the export is another": (sealed, sealed.replace("sha(bundle)", "sha(1)")),
        }
        for number in (2, 99):
            for why, (old, new) in broken.items():
                with self.subTest(number=number, why=why):
                    repo = self.numbered(f"{number}-{len(why)}", number, (old, new))
                    with self.assertRaisesRegex(Stop, why):
                        contracts.cortex(repo)

    def test_the_built_in_cortex_has_no_fields(self):
        self.assertIs(contracts.cortex(ct.ENGINE)["fields"], False)

    def test_an_edition_that_answers_wrongly_what_was_withdrawn_is_refused(self):
        """It marks withdrawn texts in another way, so the adapter would say that none was."""
        copy = self.root / "edition"
        shutil.copytree(ct.ENGINE, copy)
        store = copy / "src/store.ts"
        code = store.read_text()
        self.assertEqual(code.count("namespace, text)}"), 1)
        self.assertEqual(code.count("namespace, text)) ??"), 1)
        code = code.replace("namespace, text)}", "namespace, text + '.')}")
        store.write_text(code.replace("namespace, text)) ??", "namespace, text + '.')) ??"))
        with self.assertRaisesRegex(Stop, "tells wrongly what was withdrawn"):
            contracts.cortex(copy)

    @needs_fields
    def test_the_rehearsal_finds_them(self):
        self.assertIs(contracts.cortex(EDITION)["fields"], True)


# Another program says that a note was drawn from another one: Cortex then withdraws both together.
CONCLUDES = """
const [src, scope, db, source, drawn] = process.argv.slice(1);
const {Store} = await import(src + '/store.ts');
const {loadIdentity} = await import(src + '/identity.ts');
const store = new Store(db);
const support = [{record_id: source}, {record_id: drawn, derived_from: source}];
store.execute(loadIdentity(scope).scope, 'claim_add',
  {statement: 'A claim', support, idempotency_key: drawn});
store.close();
"""


@needs_node
class Concluded(Projected):
    """What a program concluded from a note leaves with it, and does not come back either."""

    PHRASE = "The spare key is in the blue jar"
    # More labels than the memory is asked about, as in typed_and_withdrawn().
    TYPED_AS = "[project:garden][shared][fact][fact] " + PHRASE

    def concluded(self):
        with self.project("garden"):
            source, drawn = self.outside(
                {"text": "The jar is blue and holds a key"}, {"text": self.TYPED_AS}
            )
        cfg = ct.configuration()
        src = str(Path(cfg["repo"]) / "src")
        subprocess.run(
            [
                *ct.node(),
                "--input-type=module",
                "-e",
                CONCLUDES,
                src,
                *ct.paths(cfg),
                source,
                drawn,
            ],
            env=ct.environment(cfg),
            capture_output=True,
            check=True,
            timeout=test_savia.HANG,
        )
        return source

    def gone(self):
        self.assertEqual(self.texts(), [])
        self.stopped(self.PHRASE)
        self.stopped(self.PHRASE.upper(), "lesson")

    def test_it_does_not_come_back_after_its_source_is_withdrawn(self):
        source = self.concluded()
        with self.project("garden"):
            self.withdraw(source)
            self.gone()

    def test_nor_after_its_source_is_corrected(self):
        source = self.concluded()
        with self.project("garden"):
            must(mem.change([{"text": "The jar is red", "source": "t"}], source, 1, "New"))
            self.assertEqual(self.texts(), ["[project:garden] The jar is red"])
            self.stopped(self.PHRASE)

    def test_nor_when_the_answer_of_the_withdrawal_was_lost(self):
        source = self.concluded()
        real = ct.invoke

        def lost(cfg, op, args):
            out = real(cfg, op, args)
            if op == "batch":
                raise Stop("Cortex · UNAVAILABLE")
            return out

        with self.project("garden"):
            with patch("s2.transport.invoke", side_effect=lost):
                self.assertTrue(yes(mem.change([], source, 1, "wrong"))["queued"])
            mem.flush()
            self.gone()

    def test_the_profile_keeps_no_text_of_it(self):
        source = self.concluded()
        with self.project("garden"):
            self.withdraw(source)
        for path in (home() / "receipts").rglob("*.json"):
            self.assertNotIn("blue jar", path.read_text().lower())
            self.assertNotIn('"others"', path.read_text())


@needs_node
class BuiltIn(Projected):
    """The Cortex that comes with Savia2 has no fields, and knows what was withdrawn."""

    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")

    def test_a_phrase_withdrawn_behind_several_labels_stays_withdrawn(self):
        self.stacked()

    def test_a_phrase_withdrawn_behind_many_typed_labels_stays_withdrawn(self):
        self.typed_and_withdrawn()

    def test_a_phrase_withdrawn_in_a_project_since_removed_stays_withdrawn(self):
        with self.project("cellar"):
            done = self.save("The safe is behind the clock")
            self.withdraw(done["observe"][0]["record_id"])
        projects.remove("cellar")
        with self.project("kitchen"):
            self.stopped("The safe is behind the clock")

    def lost(self, error):
        """The memory applies what it is asked to write, and its answer does not arrive."""
        invoke = ct.invoke

        def cut(cfg, op, args):
            out = invoke(cfg, op, args)
            if op == "batch":
                raise error
            return out

        return patch.object(ct, "invoke", cut)

    def test_a_withdrawal_whose_answer_was_lost_is_noted_when_it_is_asked_again(self):
        with self.project("garden"), self.project("kitchen"):
            for n, retry in enumerate((None, Refused("Cortex · CONFLICT"))):
                with self.subTest(retry=retry):
                    phrase = f"The safe number {n} is open"
                    done = self.save("[decision] [fact] [lesson] " + phrase, kind="fact")
                    with self.lost(Stop("Cortex · UNAVAILABLE")):
                        out = yes(mem.change([], done["observe"][0]["record_id"], 1, "wrong"))
                    self.assertTrue(out["queued"])
                    with self.lost(retry) if retry else contextlib.nullcontext():
                        mem.flush()
                    self.stopped(phrase)

    def test_a_correction_of_the_labels_does_not_withdraw_the_phrase(self):
        with self.project("garden"), self.project("kitchen"):
            done = self.save("[decision] [fact] [lesson] Tea, not coffee", kind="fact")
            ident = done["observe"][0]["record_id"]
            must(mem.change([{"text": "Tea, not coffee", "source": "t"}], ident, 1, "labels"))
        with self.project("garden"):
            self.assertTrue(self.save("Tea, not coffee")["verified"])

    def test_the_phrase_is_not_written_in_the_profile(self):
        with self.project("kitchen"):
            done = self.save("The safe is behind the clock")
            self.withdraw(done["observe"][0]["record_id"])
        held = [p for p in (home() / "receipts").rglob("*") if p.is_file()]
        self.assertTrue([p for p in held if p.name.startswith("phrase-")])
        for path in held:
            self.assertNotIn(b"behind the clock", path.read_bytes().lower())

    def test_a_phrase_withdrawn_without_labels_stays_withdrawn(self):
        with self.project("kitchen"):
            (ident,) = self.outside({"text": "The safe is behind the clock"})
            yes(mem.change([], ident, 1, "wrong"))
            self.stopped("The safe is behind the clock", "fact")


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

    def test_a_correction_of_the_class_alone_says_why_it_cannot_be(self):
        """The memory would hold the words of the new note as withdrawn with the old one."""
        with self.project("kitchen"):
            (ident,) = self.outside({"text": "Lunch at one", "kind": "preference"})
            for kind, why in (
                ("lesson", "only its project or class"),
                ("preference", "new content"),
            ):
                note = {"text": "[shared] Lunch at one", "source": "t", "kind": kind}
                with self.assertRaisesRegex(Stop, why):
                    mem.change([note], ident, 1, "class")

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

    def test_a_phrase_withdrawn_behind_several_labels_stays_withdrawn(self):
        self.stacked()

    def test_a_phrase_withdrawn_behind_many_typed_labels_stays_withdrawn(self):
        self.typed_and_withdrawn()

    def test_what_was_withdrawn_stays_withdrawn_after_a_rollback(self):
        copy = self.root / "edition"
        shutil.copytree(ct.ENGINE, copy)
        components.use("cortex", repo=str(copy))
        components.use("cortex", repo=EDITION)
        with self.project("kitchen"):
            done = self.save("The safe is behind the clock", kind="fact")
            self.withdraw(done["observe"][0]["record_id"])
            components.rollback("cortex")
            self.assertFalse(mem.takes_fields(ct.configuration()))
            self.stopped("The safe is behind the clock", "fact")
            self.stopped("The safe is behind the clock", "decision")
            self.assertEqual(self.texts(), [])
            self.assertTrue(self.save("The safe is open")["verified"])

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
