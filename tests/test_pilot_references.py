"""The pilot, with invented data and only public commands: references of two origins."""

import json
import subprocess
import sys

from test_savia import Fresh

from s2.base import ROOT

PILOT = ROOT / "tests/fixtures/pilot"
RULES = json.loads((PILOT / "rules.json").read_text(encoding="utf-8"))
TASK = RULES["task"]


def scope(origin, form):
    return ["--scope", f"origin={origin}", "--scope", f"format={form}"]


class Pilot(Fresh):
    def setUp(self):
        super().setUp()
        self.cli("setup", "memory", f"dome:{self.folder()}")
        script = PILOT / "compare_refs.py"
        sample = json.dumps(RULES["variants"][0]["settings"])
        samples = [f"--sample=--settings={sample}", "--sample=a-1", "--sample=A1"]
        self.cli("tool", "keep", RULES["tool"], str(script), "--does", "Compare two", *samples)
        self.ids = {r["scope"]["origin"]: self.approve(r) for r in RULES["variants"]}

    def folder(self):
        (self.root / "dome").mkdir()
        return self.root / "dome"

    def approve(self, rule):
        args = ["variant", "propose", TASK, "--tool", RULES["tool"], "--source", "pilot"]
        args += [x for k, v in rule["scope"].items() for x in ("--scope", f"{k}={v}")]
        args += [f"--set={k}={v}" for k, v in rule["settings"].items()]
        args += [f"--evidence={e}" for e in rule["evidence"]]
        args += ["--invalid-if", rule["invalid_if"]]
        (row,) = self.cli(*args)["proposals"]
        done = self.cli("memory", "approve", row["id"], "--digest", row["digest"])
        return done["approved"][0]["observe"][0]["record_id"]

    def answer(self, origin, form, left, right):
        out = self.cli("variant", "run", TASK, *scope(origin, form), "--", left, right)
        if out["way"] == "review":
            return "review"
        self.assertEqual(out["variant"], self.ids[origin])
        return out["output"]

    def test_a_v1(self):
        self.assertEqual(self.answer("A", "v1", "ab-001 7", "AB0017"), "same")
        self.assertEqual(self.answer("A", "v1", "AB-0017", "AB-17"), "different")

    def test_b_v1(self):
        self.assertEqual(self.answer("B", "v1", "AB-0017", "AB0017"), "different")

    def test_a_v2_has_no_rule(self):
        self.assertEqual(self.answer("A", "v2", "AB-0017", "AB0017"), "review")

    def test_withdrawn_and_restarted(self):
        self.assertEqual(self.answer("A", "v1", "AB-0017", "AB0017"), "same")
        done = self.cli(
            "memory", "withdraw", self.ids["A"], "--version", "1", "--reason", "No longer true"
        )
        (row,) = done["proposals"]
        self.cli("memory", "approve", row["id"], "--digest", row["digest"])
        self.cli("start")
        self.assertEqual(self.answer("A", "v1", "AB-0017", "AB0017"), "review")
        why = self.cli("how", "reconcile references", *scope("A", "v1"))["why"]
        self.assertIn(f"{self.ids['A']} withdrawn", why)
        self.assertEqual(self.answer("B", "v1", "AB-0017", "AB0017"), "different")

    def test_the_comparator_needs_its_policy(self):
        done = subprocess.run(
            [sys.executable, "-B", str(PILOT / "compare_refs.py"), "a", "a"], capture_output=True
        )
        self.assertEqual(done.returncode, 2)

    def test_the_score_of_a_file_of_cases(self):
        cases = self.root / "cases.csv"
        cases.write_text(
            "origin,format,left,right,expected\n"
            "A,v1,ab-001 7,AB0017,same\n"
            "B,v1,AB-0017,AB0017,different\n"
            "A,v2,AB-0017,AB0017,review\n"
            "A,v2,AB-0017,AB0017,same\n"
            "A,v1,AB-0017,AB0017,different\n"
            "B,v1,AB-0017,AB0017,review\n"
            "A,v1,AB-0017,AB-17,same\n"
        )
        done = subprocess.run(
            [sys.executable, "-B", str(PILOT / "score.py"), str(cases)],
            capture_output=True,
            timeout=600,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        said = json.loads(done.stdout)
        keys = "cases correct wrong_joins wrong_splits referrals unnecessary_referrals".split()
        self.assertEqual([said[k] for k in keys], [7, 3, 1, 2, 2, 1])
