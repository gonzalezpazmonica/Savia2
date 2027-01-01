#!/usr/bin/env python3
"""Score the pilot on a file of cases, through public commands, without a model or the network.

Usage: score.py CASES.csv
The file is UTF-8 CSV with the header origin,format,left,right,expected, where expected is same,
different or review. Quote a reference that holds a comma. An origin or a format that cannot be
declared as a scope, such as an empty one, has no variant: it counts as review.

It works in a temporary profile of its own, which it deletes: it connects a folder of notes, keeps
the comparator, and proposes and approves the invented rules of rules.json there. That yes is of this
rehearsal only, and nothing of yours is read or written.
"""

import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

PILOT = Path(__file__).resolve().parent
SAVIA = PILOT.parents[2] / "savia"
RULES = json.loads((PILOT / "rules.json").read_text(encoding="utf-8"))
EXPECTED = ("same", "different", "review")
VALUE = re.compile(r"[A-Za-z0-9._+-]{1,60}")


def profile(folder):
    """An environment that cannot reach the profile or the memory of the person."""
    keep = ("PATH", "LANG", "TMPDIR")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    (folder / "dome").mkdir(mode=0o700)
    return {**env, "HOME": str(folder), "SAVIA2_HOME": str(folder / "state")}


def savia(env, *args):
    done = subprocess.run(
        [sys.executable, "-B", str(SAVIA), *args],
        capture_output=True,
        env=env,
        cwd=env["HOME"],
        timeout=600,
    )
    if done.returncode:
        sys.exit(f"savia {args[0]} failed: {done.stderr.decode('utf-8', 'replace')[:300]}")
    return json.loads(done.stdout)


def prepare(env):
    savia(env, "setup", "memory", f"dome:{Path(env['HOME']) / 'dome'}")
    settings = json.dumps(RULES["variants"][0]["settings"])
    samples = [f"--sample=--settings={settings}", "--sample=a-1", "--sample=A1"]
    tool = str(PILOT / "compare_refs.py")
    savia(env, "tool", "keep", RULES["tool"], tool, "--does", "Compare two", *samples)
    for rule in RULES["variants"]:
        args = ["variant", "propose", RULES["task"], "--tool", RULES["tool"], "--source", "pilot"]
        args += [x for k, v in rule["scope"].items() for x in ("--scope", f"{k}={v}")]
        args += [f"--set={k}={v}" for k, v in rule["settings"].items()]
        args += [f"--evidence={e}" for e in rule["evidence"]]
        (row,) = savia(env, *args, "--invalid-if", rule["invalid_if"])["proposals"]
        savia(env, "memory", "approve", row["id"], "--digest", row["digest"])


def answer(env, case):
    if not all(VALUE.fullmatch(case[k]) for k in ("origin", "format")):
        return "review"
    scope = [f"--scope={k}={case[k]}" for k in ("origin", "format")]
    out = savia(env, "variant", "run", RULES["task"], *scope, "--", case["left"], case["right"])
    return "review" if out["way"] == "review" else out["output"]


def score(cases, answers):
    said = list(zip((c["expected"] for c in cases), answers))
    return {
        "cases": len(said),
        "correct": sum(e == a for e, a in said),
        # Joined what had to stay apart, or had to be looked at.
        "wrong_joins": sum(a == "same" != e for e, a in said),
        # Kept apart what had to be joined, or had to be looked at.
        "wrong_splits": sum(a == "different" != e for e, a in said),
        "referrals": sum(a == "review" for _, a in said),
        "unnecessary_referrals": sum(a == "review" != e for e, a in said),
        # Line of the file of each case that was not answered as expected.
        "lines_not_as_expected": [n for n, (e, a) in enumerate(said, 2) if e != a],
    }


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: score.py CASES.csv")
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as stream:
        cases = list(csv.DictReader(stream))
    columns = {"origin", "format", "left", "right", "expected"}
    if not cases or any(set(c) != columns or c["expected"] not in EXPECTED for c in cases):
        sys.exit("The header is origin,format,left,right,expected: same, different or review.")
    with tempfile.TemporaryDirectory(prefix="savia2-pilot-") as d:
        env = profile(Path(d).resolve())
        prepare(env)
        print(json.dumps(score(cases, [answer(env, c) for c in cases]), indent=1))


main()
