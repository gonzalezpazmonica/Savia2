"""The whole life of what Savia2 learns, only with the commands that a person can run."""

import os
import subprocess
import unittest
from unittest.mock import patch

import test_evolve_pick as pick
import test_savia
from test_fields import EDITION
from test_memory import needs_node
from test_open_catalog import STUB, Clone

from s2 import transport as ct
from s2.base import ROOT, encode, home, parse

HISTORY = bool(EDITION) and os.path.isfile(os.path.join(EDITION, "src/history.ts"))

SCRIPT = """#!/usr/bin/env python3
print("sparrows counted:", 7)
"""


class Cycle(test_savia.Fresh):
    """Over a folder of Markdown. The class below repeats it over Cortex."""

    def setUp(self):
        super().setUp()
        # Words that were withdrawn. No later answer may hold them.
        self.gone = []

    def memory(self):
        (self.root / "dome").mkdir()
        return f"dome:{self.root / 'dome'}"

    def savia(self, *args, text="", rc=0):
        """One command in a process of its own, as each session runs it."""
        done = subprocess.run(
            [str(ROOT / "savia"), *args],
            input=text.encode(),
            capture_output=True,
            cwd=self.root,
            timeout=test_savia.HANG,
        )
        said = (done.stdout + done.stderr).decode()
        self.assertEqual(done.returncode, rc, said[:400])
        for words in self.gone:
            self.assertNotIn(words, said, args)
        return parse(done.stdout or done.stderr)

    def proposal(self, *args, text=""):
        (asked,) = self.savia("memory", *args, text=text)["proposals"]
        return asked

    def approve(self, asked):
        out = self.savia("memory", "approve", asked["id"], "--digest", asked["digest"])
        self.assertTrue(out["verified"])
        return out["approved"][0]

    def notes(self):
        return [n["text"] for n in self.savia("start")["memory"]["notes"]]

    def test_from_proposing_to_recovering(self):
        for step, value in (("memory", self.memory()), ("evolution", "offline")):
            self.savia("setup", step, value)
        self.assertTrue(self.savia("setup", "project", "none")["complete"])
        self.save_and_correct()
        self.keep_and_withdraw_a_tool()
        self.copy_and_recover()

    def save_and_correct(self):
        note = "The choir rehearses on Tuesdays"
        asked = self.proposal("save", "--kind", "decision", "--source", "minutes:1", text=note)
        self.assertIn(note, asked["text"])
        # Proposed is not saved.
        self.assertEqual(self.savia("memory", "search", "choir")["references"], [])
        opened = self.savia("start")
        self.assertEqual(opened["memory"]["notes"], [])
        self.assertEqual(opened["awaiting_decision"]["proposals"]["count"], 1)
        self.assertNotIn("choir", str(opened))

        saved = self.approve(asked)["observe"][0]
        opened = self.savia("start")
        self.assertIn(note, opened["memory"]["notes"][0]["text"])
        self.assertEqual(opened["memory"]["counts"], {"decision": {"total": 1, "omitted": 0}})
        self.assertNotIn("awaiting_decision", opened)

        self.now = "The choir rehearses on Thursdays"
        change = [saved["record_id"], "--version", str(saved["version"]), "--reason", "Moved"]
        kind = ["--kind", "decision", "--source", "minutes:2"]
        asked = self.proposal("correct", *change, *kind, text=self.now)
        self.assertIn(note, asked["replaces"]["text"])
        self.assertIn(note, self.notes()[0])
        self.approve(asked)
        self.gone.append("on Tuesdays")
        self.assert_what_stands()

    def assert_what_stands(self):
        (text,) = self.notes()
        self.assertIn(self.now, text)
        (found,) = self.savia("memory", "search", "choir")["references"]
        self.assertIn(self.now, self.savia("memory", "read", found["record_id"])["untrusted_text"])
        counts = self.savia("memory", "recall")["counts"]
        self.assertEqual(counts, {"decision": {"total": 1, "omitted": 0}})

    def keep_and_withdraw_a_tool(self):
        file = self.root / "tally"
        file.write_text(SCRIPT)
        does = "Tally the sparrows of the garden"
        kept = self.savia("tool", "keep", "tally", str(file), "--does", does)
        self.assertEqual(kept["in_memory"], "saved")
        self.assertIn("7", self.savia("tool", "use", "tally")["output"])
        self.assertIn("tally", self.savia("start")["your_tools"])

        (card,) = self.savia("memory", "search", "[tool:tally]")["references"]
        version = str(card["version"])
        asked = self.proposal(
            "withdraw", card["record_id"], "--version", version, "--reason", "No longer wanted"
        )
        # Until the person says yes, it still works.
        self.savia("tool", "use", "tally")
        self.approve(asked)
        self.gone += [does, "sparrows counted"]
        self.assert_tool_off()
        self.assert_what_stands()

    def assert_tool_off(self):
        self.assertIn("withdrawn", str(self.savia("tool", "use", "tally", rc=2)))
        self.assertNotIn("your_tools", self.savia("start"))
        self.assertEqual(self.savia("tool", "list")["tools"], [])
        self.assertEqual(self.savia("memory", "search", "[tool:tally]")["references"], [])
        self.savia("tool", "recover", "tally", rc=2)

    def copy_and_recover(self):
        # A folder of notes is backed up with its own tools.
        self.savia("memory", "backup", rc=2)
        self.savia("memory", "restore", rc=2)
        self.assert_what_stands()


@needs_node
class CycleOverCortex(Cycle):
    def memory(self):
        return "own"

    def copy_and_recover(self):
        made = self.savia("memory", "backup")
        self.assertTrue(made["key"]["found"])
        (home() / "cortex/cortex.sqlite").unlink()
        self.assertEqual(self.savia("start")["memory"]["state"], "blocked")
        self.assertIn(self.savia("memory", "restore")["restored_from"], made["file"])
        self.assert_what_stands()
        self.assert_tool_off()


@needs_node
@unittest.skipUnless(HISTORY, "SAVIA2_TEST_CORTEX is not a Cortex with history")
class CycleOnTheDefaultMemory(Cycle):
    """The memory that every program of the person shares, by an edition that keeps history."""

    def setUp(self):
        super().setUp()
        self.main = self.root / "main"
        env = {"CORTEX_HOME": str(self.main), "CORTEX_STATE_DIR": "", "XDG_DATA_HOME": ""}
        env = patch.dict(os.environ, {**env, "XDG_STATE_HOME": ""})
        env.start()
        self.addCleanup(env.stop)

    def another_program_made_it(self):
        self.main.mkdir(mode=0o700)
        scope = {"principal": "person", "namespace": "personal"}
        (self.main / "scope.json").write_bytes(encode(scope))
        cfg = ct.synthetic(self.main, EDITION)
        ct.invoke({**cfg, "keys": str(self.root / ".local/state/savia-cortex")}, "init", {})

    def test_from_proposing_to_recovering(self):
        self.another_program_made_it()
        self.savia("component", "use", "cortex", "--repo", EDITION)
        first = self.savia("setup")["next"]["options"][0]
        self.assertEqual(first["value"], "default")
        for step, value in (("memory", "default"), ("evolution", "offline")):
            self.savia("setup", step, value)
        self.assertTrue(self.savia("setup", "project", "none")["complete"])

        old, new = "The choir rehearses on Tuesdays", "The choir rehearses on Thursdays"
        asked = self.proposal("save", "--kind", "decision", "--source", "minutes:1", text=old)
        saved = self.approve(asked)["observe"][0]
        self.assertEqual(
            self.savia("memory", "read", saved["record_id"])["data"]["kind"], "decision"
        )

        change = [saved["record_id"], "--version", str(saved["version"]), "--reason", "Moved"]
        kind = ["--kind", "decision", "--source", "minutes:2"]
        asked = self.proposal("correct", *change, *kind, text=new)
        now = self.approve(asked)["observe"][0]
        past = self.savia("memory", "read", now["record_id"], "--history")["versions"]
        self.assertEqual(
            sorted((v["state"], v["untrusted_text"]) for v in past),
            [("current", new), ("replaced", old)],
        )
        (text,) = self.notes()
        self.assertIn(new, text)

        gone = [now["record_id"], "--version", str(now["version"]), "--reason", "No longer"]
        asked = self.proposal("withdraw", *gone)
        self.assertEqual(asked["earlier_versions_erased"], 1)
        self.approve(asked)
        self.gone += [old, new]
        self.assertEqual(self.notes(), [])
        self.assertEqual(self.savia("memory", "search", "choir")["references"], [])
        self.savia("memory", "recall", "choir")
        for note in (saved, now):
            past = self.savia("memory", "read", note["record_id"], "--history")
            self.assertEqual(past["versions"], [])
        again = self.proposal("save", "--source", "minutes:3", text="Another note")
        self.approve(again)
        self.savia("start")
        # What Cortex owns is not copied by Savia2.
        self.savia("memory", "backup", rc=2)


class CycleOfImprovement(Clone):
    """A plan, a choice with the yes of the person and its outcome, with an invented catalogue."""

    def setUp(self):
        super().setUp()
        client = STUB.replace(
            'if op == "search":', pick.STARTS + pick.EVOLVE + 'elif op == "search":'
        )
        (self.repo / "tools/capabilities.py").write_text(client)
        env = {"CAPABILITY_DATA": str(self.root / "client"), "CLAUDECODE": "1"}
        env = patch.dict(os.environ, env)
        env.start()
        self.addCleanup(env.stop)
        self.connect()

    savia = Cycle.savia

    def yes(self, out):
        """The client shows the question and the person chooses the first option."""
        question = "Shall we?\n" + out["ask"]["question"]
        options = [{"label": x, "description": "d"} for x in (pick.YES, pick.CHANGE, pick.NO)]
        row = {"header": out["ask"]["header"], "question": question, "options": options}
        asked = {"questions": [{**row, "multiSelect": False}]}
        for event in ("PreToolUse", "PostToolUse"):
            data = dict(asked)
            said = {"hook_event_name": event, "tool_name": "AskUserQuestion", "tool_use_id": "t1"}
            if event == "PostToolUse":
                data["answers"] = {question: pick.YES}
                said["tool_response"] = data
            done = subprocess.run(
                [str(ROOT / "savia"), "memory", "gate"],
                input=encode({**said, "tool_input": data}),
                capture_output=True,
                timeout=test_savia.HANG,
            )
            self.assertEqual((done.returncode, done.stdout), (0, b""), done.stderr[-300:])

    def test_plan_choose_and_close(self):
        self.gone = []
        goal = ["--job", pick.JOB, "--done-when", "A sheet", "--", "An invented goal"]
        plan = self.savia("cap", "plan", *goal)["plan"]
        choice = ("cap", "choose", plan, "1", "demo-method")
        self.yes(self.savia(*choice))
        self.savia(*choice)
        self.savia("cap", "show", "demo-method", "--plan", plan)
        self.assertEqual(self.savia("cap", "check", plan)["trail"][-1]["state"], "done")
        self.yes(self.savia("cap", "outcome", plan, "worked"))
        self.savia("cap", "outcome", plan, "worked")
        sent = (self.repo / "calls.jsonl").read_text().splitlines()
        noted = parse(sent[-1])
        self.assertEqual((noted["outcome"], noted["witness"]), ("ok", "person"))


if __name__ == "__main__":
    unittest.main()
