"""A task created from what was read in the memory stays tied to the criteria that decided it."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from test_memory import needs_node
from test_savia import Fresh, must, yes

from s2 import basis, kept, proposals, setup
from s2 import jobs as j
from s2 import memory as mem
from s2 import transport as ct
from s2.base import ROOT, Stop, encode, home, read, save, sha

PREFERENCE = "quiero que la lámpara funcione sin internet"
OFFERS = [
    "Oferta de lámpara Alba: 20 euros, mando con cable",
    "Oferta de lámpara Brisa: 35 euros, necesita internet",
    "Oferta de lámpara Cima: 28 euros, botón en la base",
    "Oferta de lámpara Duna: 31 euros, necesita internet",
]
DRAFT = "Elijo la lámpara Alba porque quiero que la lámpara funcione sin internet.\n"
GOAL = "Choose one of the four lamp offers"


class Case:
    """The rehearsal, for each kind of memory."""

    def setUp(self):
        super().setUp()
        self.choose()
        self.preference = self.note(PREFERENCE, "preference")
        for offer in OFFERS:
            self.note(offer, "fact")
        self.dest.write_text(DRAFT)

    def note(self, text, kind):
        done = yes(mem.remember([{"text": text, "source": "test", "kind": kind}]))
        return done["observe"][0]["record_id"]

    def withdraw(self, ident):
        must(mem.change([], ident, 1, "Not any more"))

    def consult(self, query="lámpara"):
        return self.cli("memory", "recall", query)

    def create(self, *more, goal=GOAL, rc=0):
        return self.cli(
            "task", "create", "meeting-agreements", goal, "--criterion", "One offer", *more, rc=rc
        )

    def bound(self, ident):
        return [r["id"] for r in j.load(ident).get("bound", [])]

    def deliver(self, ident, rc=0):
        self.cli("task", "delegate", ident)
        return self.cli("task", "deliver", ident, str(self.dest), rc=rc)

    # C1, C2
    def test_what_would_be_bound_is_shown_before_the_task_exists(self):
        self.consult()
        out = self.create(rc=3)
        self.assertFalse(out["created"])
        (row,) = out["would_bind"]
        self.assertIn(PREFERENCE, row["text"])
        self.assertEqual(self.create(rc=3)["would_bind"], [row], "asked twice")
        self.assertEqual(
            (row["class"], row["version"], row["applies_to"]), ("preference", 1, "all")
        )
        self.assertEqual(list(j.every()), [])
        made = self.create("--decided-by", row["ref"])
        self.assertEqual(
            made["bound"], [{"id": self.preference, "version": 1, "applies_to": "all"}]
        )
        self.assertEqual(self.bound(made["id"]), [self.preference])
        self.assertEqual(j.load(made["id"])["sources"], [])

    def test_only_what_decided_is_bound(self):
        other = self.note("La lámpara del pasillo, decidido, es blanca", "decision")
        self.consult()
        rows = self.create(rc=3)["would_bind"]
        self.assertEqual(len(rows), 2)
        ref = next(r["ref"] for r in rows if PREFERENCE in r["text"])
        made = self.create("--decided-by", ref)
        self.assertEqual(self.bound(made["id"]), [self.preference])
        self.assertNotIn(other, str(j.load(made["id"])["bound"]))

    def test_a_reference_that_was_not_read_is_refused(self):
        self.consult()
        for bad in (["--decided-by", "r00000000"], ["--decided-by", "none", "--decided-by", "x"]):
            self.create(*bad, rc=2)
        self.assertEqual(list(j.every()), [])

    def test_how_and_read_consult_too(self):
        for args in (
            ("how", "choose lamp", "--said", "la lámpara"),
            ("memory", "read", self.preference),
        ):
            with self.subTest(args[0]):
                (home() / "consulted.json").unlink(missing_ok=True)
                self.cli(*args)
                rows = self.create(rc=3)["would_bind"]
                self.assertEqual([PREFERENCE in r["text"] for r in rows], [True])

    # C5
    def test_the_rehearsal_end_to_end(self):
        self.consult()
        explicit = self.create("--source", self.preference)["id"]
        # The one without a link is no longer created the ordinary way.
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        tied = self.create("--decided-by", ref)["id"]
        self.assertEqual(self.bound(explicit), [self.preference])
        self.withdraw(self.preference)
        for ident in (explicit, tied):
            with self.subTest(ident):
                self.cli("task", "delegate", ident, rc=2)
                self.assertFalse(j.show(ident)["valid"])
        self.assertEqual({job["state"] for job in j.every()}, {"ready"})

    def test_a_delivery_already_assigned_is_blocked(self):
        self.consult()
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        ident = self.create("--decided-by", ref)["id"]
        self.cli("task", "delegate", ident)
        self.withdraw(self.preference)
        out = self.cli("task", "deliver", ident, str(self.dest), rc=2)
        self.assertIn("what matters", out["error"].lower())
        self.assertEqual(j.load(ident)["state"], "assigned")

    def test_a_task_made_without_reading_behaves_as_before(self):
        made = self.create()
        self.assertEqual(
            set(made), {"id", "state", "until", "attempts", "budget"}, "nothing new in the answer"
        )
        self.assertNotIn("bound", j.load(made["id"]))
        self.withdraw(self.preference)
        self.deliver(made["id"])
        shown = j.show(made["id"])
        self.assertTrue(shown["valid"])
        self.assertEqual(shown["goal"], GOAL)

    def test_the_start_of_a_session_is_not_a_consultation(self):
        self.cli("start")
        self.assertIn("id", self.create())

    def test_a_consultation_does_not_last_for_ever(self):
        self.consult()
        later = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
        with patch("s2.basis.utc", return_value=later):
            self.assertIn("id", j.create("meeting-agreements", GOAL, ["One offer"]))

    # C4
    def test_after_withdrawal_nothing_repeats_the_criterion(self):
        self.consult()
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        # The mandate itself may quote the criterion.
        goal = "Choose a lamp: " + PREFERENCE
        ident = self.create("--decided-by", ref, goal=goal)["id"]
        self.cli("task", "delegate", ident)
        self.cli("task", "cancel", ident, "--reason", PREFERENCE)
        other = self.create("--decided-by", ref, goal=goal)["id"]
        self.withdraw(self.preference)
        said = [
            self.cli("task", "show", ident, rc=3),
            self.cli("task", "show", other, rc=3),
            self.cli("task", "delegate", other, rc=2),
            self.cli("start"),
            self.cli("memory", "impact", self.preference),
            self.cli("memory", "maintenance"),
        ]
        self.assertNotIn("sin internet", encode(said).decode())
        self.assertIn("what matters", said[1]["ask"].lower())
        # The offers are facts and stay; the tasks do not repeat what was concluded from them.
        self.assertNotIn("Alba", encode(said[:3]).decode())
        self.assertEqual(said[4]["dependencies"], 2)
        self.assertEqual(said[5]["tasks_affected"], 1)

    def test_the_facts_stay_and_a_comparison_of_facts_is_possible(self):
        self.consult()
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        self.create("--decided-by", ref)
        self.withdraw(self.preference)
        self.assertEqual(len([n for n in mem.recall("Oferta")["notes"]]), 4)
        self.consult()
        made = self.create("--decided-by", "none")
        self.dest.write_text("Alba 20, Brisa 35, Cima 28, Duna 31 euros.\n")
        self.deliver(made["id"])

    def test_corrected_blocks_as_withdrawn_does(self):
        self.consult()
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        ident = self.create("--decided-by", ref)["id"]
        new = [{"text": "[shared] [preference] quiero mando a distancia", "source": "test"}]
        must(mem.change(new, self.preference, 1, "Changed my mind"))
        self.assertFalse(j.show(ident)["valid"])

    def test_withdrawn_between_reading_and_creating_is_told(self):
        self.consult()
        self.withdraw(self.preference)
        out = self.create(rc=3)
        self.assertEqual((out["would_bind"], out["changed_since_read"]), ([], 1))
        self.assertNotIn("sin internet", encode(out).decode())
        self.assertIn("id", self.create("--decided-by", "none"))

    # C3: a mandate carries three references at most, and says what stayed out
    def ref(self, ident):
        """The reference under which the view offers a note at its first version."""
        return "r" + sha(encode([ident, 1]))[:8]

    def decided(self, ids):
        return [x for i in ids for x in ("--decided-by", self.ref(i))]

    def four(self):
        more = [self.note(f"La lámpara, preferencia número {i}", "preference") for i in range(3)]
        self.consult("[preference]")
        return [self.preference, *more]

    def test_four_criteria_are_shown_with_what_would_stay_out(self):
        ids = self.four()
        out = self.create(rc=3)
        refs = [r["ref"] for r in out["would_bind"]]
        self.assertEqual(sorted(refs), sorted(self.ref(i) for i in ids))
        left = out["left_unbound"]
        self.assertEqual((left["count"], left["refs"]), (1, refs[3:]))
        self.assertEqual([self.ref(i) for i in left["ids"]], refs[3:])
        self.assertIn("first 3", out["next"])

    def test_of_four_criteria_the_first_three_named_are_bound(self):
        ids = self.four()
        order = [ids[2], ids[0], ids[3], ids[1]]
        made = self.create(*self.decided(order))
        self.assertEqual([b["id"] for b in made["bound"]], order[:3])
        self.assertEqual(made["unbound"], {"count": 1, "ids": order[3:]})
        self.assertFalse(made["bound_in_full"])
        self.assertIn("does not stop", made["note"])
        shown = j.show(made["id"])
        self.assertEqual(shown["unbound"], made["unbound"])
        self.assertFalse(shown["bound_in_full"])
        self.assertIn("does not stop", shown["note"])
        packet = self.cli("task", "delegate", made["id"])["package"]
        self.assertEqual(packet["references"], order[:3])
        self.assertEqual(len(mem.references(packet["references"])), 3)

    def test_withdrawing_a_bound_one_of_four_stops_the_task(self):
        ids = self.four()
        made = self.create(*self.decided(ids))
        self.cli("task", "delegate", made["id"])
        self.withdraw(ids[2])
        self.cli("task", "deliver", made["id"], str(self.dest), rc=2)
        shown = self.cli("task", "show", made["id"], rc=3)
        self.assertFalse(shown["valid"])
        self.assertEqual(shown["unbound"], {"count": 1, "ids": ids[3:]})
        self.assertFalse(shown["bound_in_full"])

    def test_withdrawing_an_unbound_one_of_four_does_not_stop_the_task(self):
        ids = self.four()
        made = self.create(*self.decided(ids))
        self.cli("task", "delegate", made["id"])
        self.withdraw(ids[3])
        self.cli("task", "deliver", made["id"], str(self.dest))
        shown = j.show(made["id"])
        self.assertTrue(shown["valid"])
        self.assertIn("does not stop", shown["note"])

    def test_sources_take_their_place_among_the_three(self):
        offers = [self.note(f"Oferta de lámpara extra {i}", "fact") for i in range(3)]
        self.consult()
        sources = [x for i in offers for x in ("--source", i)]
        self.assertEqual(self.create(*sources, rc=3)["left_unbound"]["ids"], [self.preference])
        made = self.create(*sources, *self.decided([self.preference]))
        self.assertNotIn("bound", made)
        self.assertEqual(made["unbound"], {"count": 1, "ids": [self.preference]})
        packet = self.cli("task", "delegate", made["id"])["package"]
        self.assertEqual(packet["references"], offers)

    def test_a_task_fully_bound_says_nothing_about_the_limit(self):
        self.consult()
        made = self.create(*self.decided([self.preference]))
        for out in (made, j.show(made["id"])):
            self.assertFalse({"unbound", "bound_in_full", "note"} & set(out))

    def test_a_lesson_is_not_quoted_after_an_unbound_one_is_withdrawn(self):
        ids = self.four()
        goal = "Choose a lamp: La lámpara, preferencia número 2"
        made = self.create(*self.decided(ids), goal=goal)
        self.deliver(made["id"])
        digest = j.load(made["id"])["delivery"]["sha256"]
        j.review(made["id"], digest, "someone", ["c1=L1 one offer"])
        self.withdraw(ids[3])
        out = self.cli("memory", "pending")
        self.assertNotIn("número 2", encode(out).decode())

    # C6
    def test_a_bound_note_grants_nothing(self):
        self.consult()
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        bound = j.load(self.create("--decided-by", ref)["id"])
        plain = j.load(self.create("--decided-by", "none")["id"])
        for key in ("effect", "budget", "checks", "inputs", "sources"):
            self.assertEqual(bound[key], plain[key])

    # Nothing read is left out in silence
    def test_every_criterion_read_is_offered(self):
        ids = [self.note(f"La lámpara, manía {i}", "preference") for i in range(25)]
        self.consult("[preference]")
        rows = self.create(rc=3)["would_bind"]
        self.assertEqual(len(rows), len(ids) + 1)
        for i in (0, 24):
            self.assertTrue(any(r["text"] == f"La lámpara, manía {i}" for r in rows), i)

    def test_the_record_drops_nothing_for_being_long(self):
        notes = [{"id": f"n{i}.md", "text": "[shared] [preference] x"} for i in range(250)]
        basis.noted(notes)
        self.assertEqual(len(read(home() / "consulted.json")), 250)

    def test_many_criteria_are_asked_of_the_memory_by_parts(self):
        ids = [self.note(f"La lámpara, manía {i}", "preference") for i in range(8)]
        self.consult("[preference]")
        asked = []

        def counting(cfg, idents, real=ct.records):
            asked.append(len(idents))
            return real(cfg, idents)

        with patch("s2.transport.PART", 3), patch("s2.transport.records", counting):
            rows = j.create("meeting-agreements", GOAL, ["One offer"])["would_bind"]
            args = [r["ref"] for r in rows]
            made = j.create("meeting-agreements", GOAL, ["One offer"], decided_by=args)
            j.delegate(made["id"])
        self.assertEqual((len(made["bound"]), made["unbound"]["count"]), (3, len(ids) - 2))
        self.assertLessEqual(max(asked), 3)

    # C5, up to the delivery, for the two ways of binding
    def test_the_rehearsal_delivers_nothing_after_withdrawal(self):
        self.consult()
        explicit = self.create("--source", self.preference)["id"]
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        tied = self.create("--decided-by", ref)["id"]
        for ident in (explicit, tied):
            self.cli("task", "delegate", ident)
        self.withdraw(self.preference)
        for ident in (explicit, tied):
            with self.subTest(ident):
                self.cli("task", "deliver", ident, str(self.dest), rc=2)
                self.assertEqual(j.load(ident)["state"], "assigned")

    # A criterion given as a source is bound, read before or not
    def test_a_criterion_given_as_a_source_is_bound_without_having_been_read(self):
        goal = "Choose a lamp: " + PREFERENCE
        for more in ([], ["--decided-by", "none"]):
            with self.subTest(more=more):
                made = self.create("--source", self.preference, *more, goal=goal)
                self.assertEqual(self.bound(made["id"]), [self.preference])
        self.withdraw(self.preference)
        for job in list(j.every()):
            out = self.cli("task", "show", job["id"], rc=3)
            self.assertIn("what matters", out["ask"].lower())
            self.assertNotIn("sin internet", encode(out).decode())

    def test_a_fact_given_as_a_source_is_not_bound(self):
        offer = self.note("Oferta de lámpara Eco: 40 euros", "fact")
        self.assertNotIn("bound", j.load(self.create("--source", offer)["id"]))

    def test_none_with_a_source_does_not_need_the_record(self):
        (home() / "consulted.json").write_text("{")
        made = self.create("--source", self.preference, "--decided-by", "none")
        self.assertEqual(self.bound(made["id"]), [self.preference])

    # Lessons of a task that quotes the criterion
    def reviewed(self):
        self.consult()
        ref = self.create(rc=3)["would_bind"][0]["ref"]
        goal = "Choose a lamp: " + PREFERENCE
        ident = self.create("--decided-by", ref, goal=goal)["id"]
        self.deliver(ident)
        digest = j.load(ident)["delivery"]["sha256"]
        return j.review(ident, digest, "someone", ["c1=L1 one offer"])["learned"]

    def test_a_saved_lesson_is_not_quoted_after_withdrawal(self):
        yes(self.reviewed())
        self.assertIn(
            "sin internet", encode(mem.recall("meeting-agreements passed review")).decode()
        )
        self.withdraw(self.preference)
        out = self.cli("memory", "recall", "meeting-agreements passed review")
        self.assertNotIn("sin internet", encode(out).decode())
        self.assertIn("lost its source", encode(out).decode())
        said = mem.experience("meeting-agreements")
        self.assertNotIn("sin internet", encode(said).decode())
        self.assertIn("lost its source", encode(said).decode())

    def test_a_proposed_lesson_is_not_quoted_after_withdrawal(self):
        self.reviewed()
        self.assertIn("sin internet", encode(self.cli("memory", "pending")).decode())
        self.withdraw(self.preference)
        out = self.cli("memory", "pending")
        self.assertNotIn("sin internet", encode(out).decode())
        (row,) = out["proposals"]
        self.assertNotIn("digest", row)
        self.assertIn("lost its source", row["blocked"])
        self.cli("memory", "reject", row["id"])

    # A lesson is not quoted by any way out, whenever the criterion was withdrawn
    def delivered_unbound(self, *more):
        """A delivery of a task whose goal quotes the criterion it could not carry."""
        ids = self.four()
        goal = "Choose a lamp: La lámpara, preferencia número 2"
        ident = self.create(*self.decided(ids), *more, goal=goal)["id"]
        return ids[3], ident, self.deliver(ident)

    def withheld(self, out):
        self.assertNotIn("número 2", encode(out).decode())
        (row,) = out["proposals"]
        self.assertNotIn("digest", row)
        self.assertIn("lost its source", row["blocked"])

    def test_a_review_after_the_withdrawal_offers_no_lesson_to_approve(self):
        unbound, ident, out = self.delivered_unbound()
        self.withdraw(unbound)
        said = self.cli(
            "task", "review", ident, "--sha", out["sha256"], "--by", "me", "--proof", "c1=L1 one"
        )
        self.withheld(said["learned"])

    def test_a_check_after_the_withdrawal_offers_no_lesson_to_approve(self):
        script = self.root / "check"
        script.write_text("#!/bin/sh\nexit 0\n")
        kept.keep("fine", script, "Check", sample=[], shared=True)
        ids = self.four()
        goal = "Choose a lamp: La lámpara, preferencia número 2"
        ident = self.create(*self.decided(ids), "--check", "c1=fine", goal=goal)["id"]
        self.cli("task", "delegate", ident)
        self.withdraw(ids[3])
        said = self.cli("task", "deliver", ident, str(self.dest))
        self.withheld(said["review"]["learned"])

    def test_a_digest_seen_before_the_withdrawal_does_not_save_the_lesson(self):
        (row,) = self.reviewed()["proposals"]
        self.withdraw(self.preference)
        with self.assertRaisesRegex(Stop, "lost its source"):
            proposals.approve([(row["id"], row["digest"])])
        self.assertEqual(len(proposals.waiting()), 1)

    def test_nor_does_it_save_one_when_the_withdrawn_one_was_left_unbound(self):
        unbound, ident, out = self.delivered_unbound()
        digest = out["sha256"]
        (row,) = j.review(ident, digest, "someone", ["c1=L1 one offer"])["learned"]["proposals"]
        self.withdraw(unbound)
        with self.assertRaisesRegex(Stop, "lost its source"):
            proposals.approve([(row["id"], row["digest"])])

    def test_a_withdrawn_fact_does_not_refuse_the_yes_already_asked(self):
        offer = self.note("Oferta de lámpara Eco: 40 euros", "fact")
        ident = self.create("--source", offer)["id"]
        digest = self.deliver(ident)["sha256"]
        lesson = j.review(ident, digest, "someone", ["c1=L1 one offer"])["learned"]
        self.withdraw(offer)
        self.assertTrue(yes(lesson)["verified"])
        self.assertIn("lost its source", encode(mem.experience("meeting-agreements")).decode())

    def test_a_lesson_read_by_its_identifier_is_not_quoted(self):
        ident = yes(self.reviewed())["observe"][0]["record_id"]
        self.assertIn("sin internet", mem.view(ident)["untrusted_text"])
        self.withdraw(self.preference)
        out = self.cli("memory", "read", ident)
        self.assertNotIn("sin internet", encode(out).decode())
        self.assertIn("lost its source", out["untrusted_text"])

    def test_the_history_of_a_lesson_is_not_quoted(self):
        ident = yes(self.reviewed())["observe"][0]["record_id"]
        before = mem.view(ident)["untrusted_text"]
        self.withdraw(self.preference)

        def kept_history(cfg, command, args, real=ct.invoke):
            if command != "history":
                return real(cfg, command, args)
            row = {"record_id": ident, "text": before, "state": "current"}
            return {"versions": [row], "truncated": False}, []

        with patch("s2.transport.invoke", kept_history):
            out = mem.view(ident, history=True)
        self.assertNotIn("sin internet", encode(out).decode())
        self.assertIn("lost its source", out["versions"][0]["untrusted_text"])

    def test_the_old_text_of_a_change_to_such_a_lesson_is_not_quoted(self):
        (offered,) = self.reviewed()["proposals"]
        self.withdraw(self.preference)
        row = {**offered, "replaces": {"id": "a", "version": 1, "text": offered["text"]}}
        proposals.withhold([row])
        self.assertNotIn("sin internet", encode(row).decode())

    def test_the_lessons_ask_the_memory_by_parts(self):
        ids = [self.note(f"La lámpara, manía {i}", "preference") for i in range(8)]
        self.consult("[preference]")
        rows = self.create(rc=3)["would_bind"]
        made = self.create(*[x for r in rows for x in ("--decided-by", r["ref"])])
        self.deliver(made["id"])
        digest = j.load(made["id"])["delivery"]["sha256"]
        j.review(made["id"], digest, "someone", ["c1=L1 one offer"])
        self.withdraw(ids[0])
        asked = []

        def counting(cfg, idents, real=ct.records):
            asked.append(len(idents))
            return real(cfg, idents)

        with patch("s2.transport.PART", 3), patch("s2.transport.records", counting):
            (row,) = proposals.pending()["proposals"]
        self.assertNotIn("digest", row)
        self.assertLessEqual(max(asked), 3)

    # What the views of the limit and of a change say
    def test_a_new_reading_ends_the_notice_of_a_change(self):
        self.consult()
        self.withdraw(self.preference)
        self.assertEqual(self.create(rc=3)["changed_since_read"], 1)
        self.consult()
        self.assertIn("id", self.create())

    def test_a_change_not_yet_told_outlives_a_new_reading(self):
        self.consult()
        self.withdraw(self.preference)
        self.consult()
        self.assertEqual(self.create(rc=3)["changed_since_read"], 1)

    def test_with_the_room_taken_by_sources_none_is_said_to_be_bound(self):
        offers = [self.note(f"Oferta de lámpara extra {i}", "fact") for i in range(3)]
        self.consult()
        out = self.create(*[x for i in offers for x in ("--source", i)], rc=3)
        self.assertNotIn("first 0", out["next"])
        self.assertIn("no room", out["next"])

    def test_impact_and_maintenance_name_the_tasks_left_unbound(self):
        ids = self.four()
        made = self.create(*self.decided(ids))
        self.assertEqual(
            j.impact(ids[3]), {"dependencies": 0, "revalidate": [], "unbound_in": [made["id"]]}
        )
        self.assertNotIn("unbound_in", j.impact(ids[0]))
        self.withdraw(ids[3])
        out = j.maintenance()
        self.assertEqual((out["tasks_affected"], out["review_unbound"]), (0, [made["id"]]))

    # State that is damaged or made before
    def test_readings_that_no_longer_count_are_removed(self):
        before = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        with patch("s2.basis.utc", return_value=before):
            basis.noted([{"id": "old.md", "text": "[shared] [preference] x"}])
        self.consult()
        self.assertNotIn("old.md", (home() / "consulted.json").read_text())

    def test_a_record_with_another_shape_does_not_stop_reading(self):
        row = {"id": "a", "memory": "main", "project": None}
        for bad in ('{"a": 1}', "[1]", encode([row]).decode(), encode([{**row, "at": 5}]).decode()):
            with self.subTest(bad):
                (home() / "consulted.json").write_text(bad)
                self.create(rc=2)
                self.consult()
                self.create(rc=3)

    def test_security_says_what_the_record_of_readings_keeps(self):
        text = (ROOT / "SECURITY.md").read_text()
        self.assertIn("consulted.json", text.split("## What it stores")[1].split("\n## ")[0])

    def test_a_damaged_record_of_what_was_read_is_told(self):
        self.consult()
        (home() / "consulted.json").write_text("{")
        self.create(rc=2)
        self.assertEqual(list(j.every()), [])
        self.assertIn("id", self.create("--decided-by", "none"))
        self.consult()
        self.create(rc=3)

    def test_a_task_saved_before_this_still_works(self):
        ident = self.create("--source", self.preference)["id"]
        file = j.path(ident)
        job = read(file)
        # As main saves it: a criterion given as a source is only among the sources.
        job.pop("bound", None)
        self.assertNotIn("bound", job)
        save(file, job)
        self.deliver(ident)


class Dome(Case, Fresh):
    def choose(self):
        dome = self.root / "dome"
        dome.mkdir()
        setup.answer("memory", f"dome:{dome}")


@needs_node
class Cortex(Case, Fresh):
    def choose(self):
        setup.answer("memory", "own")
