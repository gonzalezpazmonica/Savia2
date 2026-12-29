"""The whole life of what Savia2 learns, only with the commands that a person can run."""

import subprocess
import unittest

import test_savia
from test_memory import needs_node

from s2.base import ROOT, home, parse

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


if __name__ == "__main__":
    unittest.main()
