"""The result of a plan, said and sent method by method. The data is invented."""

import json
import os
import unittest
from unittest.mock import patch

from test_evolve_pick import EVOLVE, STARTS, Picking, tick
from test_open_catalog import REAL, STUB
from test_savia import Fresh

from s2 import components
from s2 import open_catalog as oc
from s2.base import Stop, home

# Like the catalogue since it takes `--of` and `blocked`. "old" in trouble.txt makes it the one
# before, which argparse refuses on its own. "disk:ID" makes it fail for the result of one method.
PARSER = '    o = p.parse_args(rest)\n'
EACH = """
    word = root / "trouble.txt"
    older = word.exists() and "old" in word.read_text()
    p._option_string_actions["--outcome"].choices = ["ok", "fail"] + ([] if older else ["blocked"])
    if not older:
        p.add_argument("--of", action="append", default=[])
    o = p.parse_args(rest)
"""
NOTE = """    elif o.outcome:
        of = getattr(o, "of", [])
        if any(f"disk:{a}" in trouble for a in of):
            sys.exit("Error: the disk went away")
        used = [a for a in old["active"] if a in old["loaded"]]
        if not used:
            sys.exit("Error: nothing active was loaded: there is nothing to learn from")
        if odd := [a for a in of if a not in used]:
            sys.exit(f"Error: {odd[0]}: not active or never loaded, so there is nothing")
        noted = old.get("noted", {})
        free = [a for a in used if (not of or a in of) and a not in noted]
        if not free:
            sys.exit("Error: that outcome is already noted")
        names = ", ".join(free)
        if o.outcome == "blocked":
            print(f"Nothing is noted against {names}: it could not be tried.")
        elif o.outcome == "fail" and len(free) > 1 and not of:
            sys.exit(f"Error: which one led to it? Say it with --of: {names}")
        else:
            noted = {**noted, **{a: o.outcome for a in free}}
            state.write_text(json.dumps({**old, "noted": noted}))
            print(f"Noted ({o.witness}: {o.outcome}) for {names}.")
"""


def client():
    head, _, rest = EVOLVE.partition("    elif o.outcome:\n")
    _, mark, tail = rest.partition('    elif not o.pick and "sure" in trouble:\n')
    assert PARSER in head and mark
    text = head.replace(PARSER, EACH) + NOTE + mark + tail
    return STUB.replace('if op == "search":', STARTS + text + 'elif op == "search":')


A, B = "demo-method", "far-method"


class Each(Picking):
    # The tests of choosing run in their own file: here only what is said of each method.
    for name in [n for n in dir(Picking) if n.startswith("test_")]:
        vars()[name] = None
    del name

    def setUp(self):
        super().setUp()
        (self.repo / "tools/capabilities.py").write_text(client())
        self.connect()

    def two(self, read=(A, B)):
        plan = self.plan("Invented private goal")
        self.agreed(plan, 1, A)
        self.agreed(plan, 2, B)
        for method in read:
            self.read(plan, method)
        return plan

    def one(self):
        plan = self.plan()
        self.agreed(plan)
        self.read(plan, A)
        return plan

    def read(self, plan, method):
        self.cli("cap", "show", method, "--plan", plan)

    def say(self, plan, *words, rc=0):
        return self.cli("cap", "outcome", plan, *words, rc=rc)

    def approve(self, plan, *words, rc=0):
        """The screen is shown, the person says yes, and the same command runs again."""
        shown = self.say(plan, *words)
        self.answer(shown)
        return shown["ask"]["question"], self.say(plan, *words, rc=rc)

    def sent_results(self):
        """(result, methods named) of everything the catalogue was told, in order."""
        return [
            (c["outcome"], c.get("of", [])) for c in self.sent() if c["outcome"] and not c["check"]
        ]

    def trouble(self, word):
        (self.repo / "trouble.txt").write_text(word)

    def line_of(self, screen, method):
        return next(r for r in screen.split("\n") if r.startswith(f"Method {method}:"))

    # C1
    def test_the_screen_says_method_by_method_what_is_counted(self):
        plan = self.two()
        screen = self.say(plan, f"{A}=worked", f"{B}=unused")["ask"]["question"]
        self.assertIn("it worked", self.line_of(screen, A))
        self.assertIn("counted", self.line_of(screen, A))
        self.assertIn("not sent", self.line_of(screen, B))
        screen = self.say(plan, f"{A}=blocked")["ask"]["question"]
        self.assertIn("counts nothing against it", self.line_of(screen, A))
        self.assertIn("not said", self.line_of(screen, B))
        self.assertEqual(self.sent_results(), [])

    def test_without_the_yes_nothing_is_sent(self):
        plan = self.two()
        for _ in range(2):
            out = self.say(plan, f"{A}=worked", f"{B}=failed")
            self.assertFalse(out["changed"])
        self.assertEqual(self.sent_results(), [])

    def test_only_methods_chosen_in_the_plan_can_be_named(self):
        plan = self.two()
        for words in (
            ["demo-guard=worked"],
            [f"{A}=excellent"],
            [f"{A}=worked", f"{A}=failed"],
            [f"{A}=worked", "failed"],
            ["worked", "failed"],
            [f"{A}="],
        ):
            with self.subTest(words=words):
                self.unchanged(lambda w=words: self.say(plan, *w, rc=2))

    # C2, four sentences
    def test_each_method_is_sent_its_own_result_with_of(self):
        plan = self.two()
        _, out = self.approve(plan, f"{A}=worked", f"{B}=failed")
        self.assertEqual(self.sent_results(), [("ok", [A]), ("fail", [B])])
        self.assertEqual(out["state"], "done")
        self.assertEqual({k: v["state"] for k, v in out["methods"].items()}, {A: "counted", B: "counted"})
        self.assertIn("already", self.say(plan, f"{A}=failed", rc=2)["error"])

    def test_a_loaded_method_that_did_not_run_gets_no_success(self):
        plan = self.two()
        out = self.say(plan, "worked")
        self.assertNotIn("ask", out)
        self.assertIn(f"{B}=", out["next"])
        self.approve(plan, f"{A}=worked", f"{B}=unused")
        self.assertEqual(self.sent_results(), [("ok", [A])])

    def test_a_block_of_the_environment_is_not_a_failure_of_the_method(self):
        plan = self.two()
        _, out = self.approve(plan, f"{A}=blocked", f"{B}=failed")
        self.assertEqual(self.sent_results(), [("blocked", [A]), ("fail", [B])])
        self.assertEqual(out["methods"][A]["state"], "blocked")
        # It has no outcome yet: it is noted when it can be tried.
        screen, _ = self.approve(plan, f"{A}=worked")
        self.assertIn("already", self.line_of(screen, B))
        self.assertEqual(self.sent_results()[-1], ("ok", [A]))

    def test_a_failure_of_several_methods_asks_whose_it_is(self):
        plan = self.two()
        out = self.unchanged(lambda: self.say(plan, "failed"))
        self.assertFalse(out["changed"])
        self.assertNotIn("ask", out)
        for part in (f"{A}=", f"{B}=", "failed"):
            self.assertIn(part, out["next"])
        self.assertEqual(self.sent_results(), [])

    # C3
    def test_one_method_is_said_and_sent_as_before(self):
        for word, sent in (("worked", "ok"), ("failed", "fail")):
            with self.subTest(word):
                plan = self.one()
                screen, out = self.approve(plan, word)
                self.assertIn(A, screen)
                self.assertEqual(self.sent_results()[-1], (sent, []))
                self.assertTrue(out["changed"])
                self.assertIn(f"Noted (person: {sent})", out["catalogue_without_authority"][0])
                self.say(plan, word, rc=2)
        self.assertFalse(any(c["check"] and c.get("of") for c in self.sent()))

    # C4
    def test_an_older_catalogue_is_sent_no_attribution(self):
        plan = self.two()
        self.trouble("old")
        screen, out = self.approve(plan, f"{A}=worked", f"{B}=failed")
        for method in (A, B):
            self.assertIn("older", self.line_of(screen, method))
            self.assertEqual(out["methods"][method]["state"], "local")
        self.assertIn("older", out["note"])
        self.assertEqual(self.sent_results(), [])
        self.assertEqual(self.check(plan)["trail"][-1]["methods"][A]["result"], "worked")

    def test_an_older_catalogue_is_not_sent_a_block(self):
        plan = self.one()
        self.trouble("old")
        screen, out = self.approve(plan, "blocked")
        self.assertIn("older", self.line_of(screen, A))
        self.assertEqual((out["methods"][A]["state"], self.sent_results()), ("local", []))

    def test_an_older_catalogue_still_counts_the_only_method(self):
        plan = self.one()
        self.trouble("old")
        self.approve(plan, "failed")
        self.assertEqual(self.sent_results(), [("fail", [])])

    def test_the_answer_of_an_older_one_to_the_send_counts_nothing_either(self):
        plan = self.two()
        self.trouble("old")
        with patch.object(oc, "takes_each", lambda *a: True):
            self.answer(oc.outcome(plan, [f"{A}=worked", f"{B}=blocked"]))
            out = oc.outcome(plan, [f"{A}=worked", f"{B}=blocked"])
        self.assertEqual({v["state"] for v in out["methods"].values()}, {"local"})
        self.assertIn("older", out["note"])

    def test_another_error_is_not_taken_for_an_older_catalogue(self):
        plan = self.two()
        real = oc.evolved

        def broken(cfg, words, *args):
            if "--check" in args:
                raise Stop("Open catalogue · nothing was noted: Error: the disk went away")
            return real(cfg, words, *args)

        with patch.object(oc, "evolved", broken), self.assertRaisesRegex(Stop, "disk"):
            oc.outcome(plan, [f"{A}=worked"])
        self.assertEqual(self.sent_results(), [])

    # C5
    def test_a_partial_send_is_said_and_a_repeat_counts_nothing_twice(self):
        plan = self.two(read=(A,))
        words = (f"{A}=worked", f"{B}=failed")
        _, out = self.approve(plan, *words)
        self.assertEqual(out["state"], "partial")
        self.assertEqual(out["methods"][A]["state"], "counted")
        self.assertEqual(out["methods"][B]["state"], "refused")
        self.assertIn("never loaded", out["methods"][B]["catalogue"])
        self.read(plan, B)
        before = len(self.sent_results())
        screen, out = self.approve(plan, *words)
        self.assertIn("already counted", self.line_of(screen, A))
        self.assertEqual(self.sent_results()[before:], [("fail", [B])])
        self.assertEqual(out["state"], "done")
        self.assertIn("already", self.say(plan, *words, rc=2)["error"])

    def test_an_error_for_one_method_leaves_it_unconfirmed(self):
        plan = self.two()
        self.trouble(f"disk:{B}")
        words = (f"{A}=worked", f"{B}=failed")
        _, out = self.approve(plan, *words)
        self.assertEqual((out["state"], out["methods"][B]["state"]), ("partial", "unconfirmed"))
        self.assertIn("cap check", out["next"])
        self.trouble("")
        before = len(self.sent_results())
        self.approve(plan, *words)
        self.assertEqual(self.sent_results()[before:], [("fail", [B])])

    def test_a_send_cut_halfway_keeps_what_was_confirmed(self):
        plan = self.two()
        words = [f"{A}=worked", f"{B}=failed"]
        self.answer(self.say(plan, *words))
        real = oc.evolved

        def cut(cfg, msg, *args):
            if f"--of={B}" in args and "--check" not in args:
                raise KeyboardInterrupt
            return real(cfg, msg, *args)

        with patch.object(oc, "evolved", cut), self.assertRaises(KeyboardInterrupt):
            oc.outcome(plan, words)
        row = self.check(plan)["trail"][-1]
        self.assertEqual(row["methods"][A]["state"], "counted")
        self.assertEqual(row["methods"][B]["state"], "unconfirmed")
        before = len(self.sent_results())
        screen, _ = self.approve(plan, *words)
        self.assertIn("already counted", self.line_of(screen, A))
        self.assertEqual(self.sent_results()[before:], [("fail", [B])])

    def test_what_the_catalogue_already_had_is_not_said_to_be_counted_now(self):
        plan = self.two()
        words = [f"{A}=worked", f"{B}=failed"]
        self.approve(plan, *words)
        f = home() / "evolve" / f"{plan}.json"
        rec = json.loads(f.read_text())
        rec["log"].pop()
        f.write_text(json.dumps(rec))
        _, out = self.approve(plan, *words)
        self.assertEqual({v["state"] for v in out["methods"].values()}, {"already"})

    def test_when_nothing_is_confirmed_it_is_an_error(self):
        plan = self.two(read=())
        _, out = self.approve(plan, f"{A}=worked", f"{B}=failed", rc=2)
        self.assertIn("was loaded", out["error"])

    def test_a_result_noted_by_an_earlier_version_stays_closed(self):
        plan = self.two()
        f = home() / "evolve" / f"{plan}.json"
        rec = json.loads(f.read_text())
        rec["log"].append({"what": "outcome", "result": "partly", "state": "done", "ask": "e-0"})
        f.write_text(json.dumps(rec))
        self.assertIn("already", self.say(plan, f"{A}=worked", rc=2)["error"])

    # C6
    def test_only_the_method_the_result_and_the_witness_travel(self):
        plan = self.two()
        self.approve(plan, f"{A}=worked", f"{B}=failed")
        for call in (c for c in self.sent() if c["outcome"] and not c["check"]):
            given = {k for k, v in call.items() if v}
            self.assertEqual(given, {"outcome", "witness", "of", "project"})
            self.assertTrue(call["project"].startswith(str(home())))


@unittest.skipUnless(REAL, "No clone of open-capability-catalog. Set SAVIA2_CATALOG")
class RealEach(Fresh):
    """With the connected edition, whichever it is: counted by method, or noted here only."""

    def setUp(self):
        super().setUp()
        self.data = self.root / "client"
        env = {"CAPABILITY_DATA": str(self.data), "SAVIA_WORKSPACE": str(self.root / "savia")}
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        components.use("catalog", repo=REAL)

    def test_two_methods_against_the_real_catalogue(self):
        jobs = ["code: debug an intermittent error", "testing: write unit tests"]
        plan = oc.plan("Fix an invented bug", jobs, "A passing test")
        pid, picks = plan["plan"], []
        for number, row in enumerate(plan["jobs_without_authority"], 1):
            method = next(
                c["id"]
                for c in row["candidates"]
                if "unconfirmed source" not in c.get("marks", []) and c["id"] not in picks
            )
            picks.append(method)
            tick(oc.choose(pid, number, method)["ask"]["header"])
            oc.choose(pid, number, method)
            oc.follow(pid, method)
        words = [f"{picks[0]}=worked", f"{picks[1]}=failed"]
        tick(oc.outcome(pid, words)["ask"]["header"])
        out = oc.outcome(pid, words)
        states = [out["methods"][m]["state"] for m in picks]
        seen = self.data / "evolution/experience.json"
        if states == ["local", "local"]:
            self.assertFalse(seen.exists())
            return
        self.assertEqual(states, ["counted", "counted"])
        kept = json.loads(seen.read_text())
        self.assertEqual(
            [(kept[m]["ok"], kept[m]["fail"]) for m in picks], [(1, 0), (0, 1)]
        )


# Their own tests run in their file.
del Picking

if __name__ == "__main__":
    unittest.main()
