"""The trial spends what it is allowed, marks its own answers well and can say no to Savia2."""

import contextlib
import io
import json
import os
import random
import subprocess
import sys
import unittest
from argparse import Namespace
from pathlib import Path

from test_open_catalog import Clone

from s2.base import ROOT, Stop
from tools import trial

FAKE = """#!{python}
import json, os, re, sys
args = sys.argv[1:]
if args == ["--version"]:
    sys.exit(print("0.0 (fake)"))
mode, log = open("{folder}/mode").read(), open("{folder}/log", "a")
savia = os.path.exists("CLAUDE.md")
cap = float(next(a.split("=")[1] for a in args if a.startswith("--max-budget-usd")))
print(json.dumps([args, os.getcwd(), os.environ.get("SAVIA2_PROJECT")]), file=log)
cost = 0.10 if savia else 0.30
answer = {{"sales": 0, "port": 8443}}["port" if "app.ini" in args[-1] else "sales"]
if mode == "worse" and savia:
    answer = 1
end = "success"
if cost > cap:
    cost, end = cap, "error_max_budget_usd"
if mode == "broken":
    sys.exit("not signed in")
if mode == "free":
    cost = 0
use = dict(inputTokens=10, cacheCreationInputTokens=20, cacheReadInputTokens=70, outputTokens=5)
print(json.dumps(dict(
    type="result", subtype=end, is_error=end != "success", total_cost_usd=cost, num_turns=2,
    modelUsage=dict(demo=use), permission_denials=[], result='Done. {{"answer": %s}}' % answer)))
"""


class Trial(Clone):
    def setUp(self):
        super().setUp()
        self.cli = self.root / "claude"
        self.cli.write_text(FAKE.format(python=sys.executable, folder=self.root))
        self.cli.chmod(0o755)
        self.out = self.root / "out.jsonl"
        self.mode("fine")

    def mode(self, value):
        (self.root / "mode").write_text(value)

    def run_it(self, **kw):
        a = {"budget": 5, "model": None, "repeat": 1, "cases": ["port", "sales"]}
        a = Namespace(**{**a, "catalogue": str(self.repo), **kw})
        with contextlib.redirect_stdout(io.StringIO()) as said:
            rows = trial.trial(a, str(self.cli), self.out)
        self.said = said.getvalue()
        return rows

    def calls(self):
        return [json.loads(r) for r in (self.root / "log").read_text().splitlines()]

    def test_both_get_the_same_and_the_profile_is_not_touched(self):
        self.connect()
        before = {p: p.read_bytes() for p in (self.root / "state").rglob("*") if p.is_file()}
        rows = self.run_it()
        self.assertEqual([r["right"] for r in rows], [True, True, False, False])
        self.assertEqual(rows[0]["read"], 100)
        by_case = {}
        for args, cwd, _ in self.calls():
            by_case.setdefault(args[-1], []).append(cwd)
        self.assertEqual([len(set(v)) for v in by_case.values()], [2, 2])
        # They take turns to go first, and nothing is left behind.
        self.assertEqual([r["variant"] for r in rows], ["A", "B", "B", "A"])
        self.assertFalse(any(Path(c[1]).exists() for c in self.calls()))
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertTrue(all("--setting-sources=project" in c[0] for c in self.calls()))

    def test_the_budget_is_a_wall_and_it_resumes(self):
        self.run_it(budget=0.55)
        rows = trial.load(self.out)
        self.assertLessEqual(sum(r["usd"] for r in rows), 0.55)
        self.assertIn("Stopped", self.said)
        caps = [float(a.split("=")[1]) for c in self.calls() for a in c[0] if "max-budget" in a]
        self.assertEqual(caps[0], 0.55)
        self.assertTrue(all(x > y for x, y in zip(caps, caps[1:])))
        many = len(self.calls())
        self.run_it(budget=5)
        self.assertEqual(len(self.calls()), 4)
        self.assertLess(many, 4)
        self.assertRaises(Stop, self.run_it, model="other")

    def test_a_cut_session_is_repeated_and_does_not_count(self):
        self.run_it(budget=0.2, cases=["sales"])
        self.assertEqual(trial.load(self.out)[-1]["end"], "error_max_budget_usd")
        self.assertRaises(Stop, trial.report, trial.load(self.out))
        self.run_it(cases=["sales"])
        self.assertEqual(trial.report(trial.load(self.out))["cases"]["sales"]["pairs"], 1)

    def test_it_stops_when_it_cannot_measure(self):
        for mode, why in (("broken", "not signed in"), ("free", "estimate")):
            self.mode(mode)
            with self.assertRaisesRegex(Stop, why):
                self.run_it()
        self.assertEqual(trial.load(self.out), [])

    def test_an_agent_cannot_spend_by_itself(self):
        command = [sys.executable, "-B", str(ROOT / "tools/trial.py"), "--budget", "1"]
        path = f"{self.root}:{os.environ['PATH']}"
        for env, why in (({"CLAUDECODE": "1"}, "outside a Claude"), ({"CLAUDECODE": ""}, "--yes")):
            done = subprocess.run(
                command,
                env={**os.environ, "PATH": path, **env},
                cwd=self.root,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
            )
            self.assertEqual(done.returncode, 1)
            self.assertIn(why, done.stderr)
        self.assertFalse((self.root / "log").exists())


class Marks(unittest.TestCase):
    def test_answers(self):
        for answer, expected, good in (
            ("1,234.5", 1234.5, True),
            (12, 13, False),
            (None, 13, False),
            (["B", "a "], ["a", "b"], True),
            (["a"], ["a", "b"], False),
            ("a, b", ["a", "b"], False),
            ([67, 3], [3, 67], False),
            ([3, "67"], [3, 67], True),
            ("customer 003", "Customer 003", True),
            ({"a": 1}, 1, False),
        ):
            self.assertEqual(trial.right(answer, expected), good, (answer, expected))
        self.assertEqual(trial.said('{"answer": 1} so {"answer": [1, {"x": 2}]}\n'), [1, {"x": 2}])
        for nothing in ("", None, "{" * 5000, '{"other": 1}'):
            self.assertIsNone(trial.said(nothing))

    def rows(self, cost_b, right_b=True, cases=8):
        out = []
        for i in range(cases):
            for v, usd, ok in (("A", 1, True), ("B", cost_b, right_b)):
                row = {"case": f"c{i}", "repeat": 1, "variant": v, "usd": usd, "right": ok}
                out.append(
                    {**row, "read": 9, "written": 1, "denied": 0, "end": "success", "setting": 1}
                )
        return out

    def test_the_verdict_can_go_against_savia2(self):
        for rows, said in (
            (self.rows(0.5), "less"),
            (self.rows(2), "more"),
            (self.rows(0.1, right_b=False), "worse"),
            (self.rows(0.5, cases=4), "Not conclusive"),
        ):
            self.assertIn(said, trial.report(rows)["verdict"])
        self.assertAlmostEqual(trial.chance(8, 0), 2 / 256)
        self.assertEqual(trial.chance(3, 3), 1)

    def test_controls_are_told_apart(self):
        rows = self.rows(0.5)
        for v, usd in (("A", 1), ("B", 3)):
            rows.append({**rows[0], "case": "port", "variant": v, "usd": usd})
        data = trial.report(rows)
        self.assertIn("less", data["verdict"])
        self.assertEqual(data["savia2_cost_change"], {"to_compute": "-50 %", "controls": "+200 %"})

    def test_repeating_a_case_does_not_make_it_more_certain(self):
        rows = [{**r, "case": "one", "repeat": i // 2} for i, r in enumerate(self.rows(0.5))]
        self.assertIn("Not conclusive", trial.report(rows)["verdict"])

    def test_the_same_case_is_always_the_same(self):
        import tempfile

        for name, make in trial.CASES.items():
            got = []
            for _ in range(2):
                with tempfile.TemporaryDirectory() as d:
                    asked = make(random.Random(name), Path(d))
                    got.append((asked, {p.name: p.read_bytes() for p in Path(d).iterdir()}))
            self.assertEqual(got[0], got[1], name)
            self.assertTrue(trial.right(got[0][0][1], got[0][0][1]))


if __name__ == "__main__":
    unittest.main()
