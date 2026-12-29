"""The hook that shortens what a command prints, and the rules that make the client ask."""

import io
import json
import os
import re
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from test_savia import Fresh

from s2 import brief, jobs, start
from s2.base import ROOT


class Output(Fresh):
    def fire(self, command, text, session="one", agent=None, **response):
        event = {
            "session_id": session,
            "agent_id": agent,
            "cwd": "/x",
            "tool_input": {"command": command},
            "tool_response": {"stdout": text, "stderr": "", "isImage": False, **response},
        }
        with redirect_stdout(io.StringIO()) as said:
            brief.hook(json.dumps(event).encode())
        if not said.getvalue():
            return None
        out = json.loads(said.getvalue())["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUse")
        return out["updatedToolOutput"]

    def long(self, tail="done"):
        rows = [f"step {i} of the build" for i in range(900)]
        rows[500] = "ERROR in checkout"
        return "\n".join([*rows, tail])

    def test_long_outputs_arrive_reduced_and_can_be_read(self):
        out = self.fire("make", self.long(), interrupted=False)
        self.assertLess(len(out["stdout"]), 3400)
        self.assertIn("501: ERROR in checkout", out["stdout"])
        self.assertEqual(out["interrupted"], False)
        ident = re.search(r"brief (o-[0-9a-f]{8})", out["stdout"])[1]
        self.assertEqual(brief.look(ident, find="step 77 of")["output"], "78: step 77 of the build")

    def test_what_is_short_or_asked_to_be_read_is_not_touched(self):
        self.assertIsNone(self.fire("make", "fine"))
        self.assertIsNone(self.fire("make", self.long()[:5000]))
        for i, command in enumerate(
            ("cat a", "cd x && git diff", "git -C x show a", "sed -n 1,900p a", "ls | head -900")
        ):
            self.assertIsNone(self.fire(command, self.long(str(i))), command)
        self.assertIsNone(self.fire("./savia cap show x", self.long()))
        self.assertIsNone(self.fire("make", self.long(), isImage=True))
        with patch.dict(os.environ, {"SAVIA2_BRIEF": "off"}):
            self.assertIsNone(self.fire("make", self.long()))

    def test_the_same_output_is_not_read_twice(self):
        text = "row of a file\n" * 100
        self.assertIsNone(self.fire("cat a", text))
        again = self.fire("cat a", text)["stdout"]
        self.assertLess(len(again), 250)
        ident = re.search(r"o-[0-9a-f]{8}", again)[0]
        self.assertIn("row of a file", brief.look(ident)["output"])
        self.assertIsNone(self.fire("cat a", text + "changed"))
        # Others have not read it: another conversation, or a subagent of this one.
        self.assertIsNone(self.fire("cat a", text, session="two"))
        self.assertIsNone(self.fire("cat a", text, agent="helper"))

    def test_after_compacting_it_is_shown_again(self):
        text = "row of a file\n" * 100
        for source, lost in (("compact", True), ("clear", True), ("resume", False)):
            with self.subTest(source):
                self.fire("cat a", text)
                self.assertIsNotNone(self.fire("cat a", text))
                with redirect_stdout(io.StringIO()):
                    start.hook({"session_id": "one", "source": source})
                self.assertEqual(self.fire("cat a", text) is None, lost)

    def test_if_the_whole_is_gone_the_output_is_shown(self):
        text = "row of a file\n" * 100
        self.fire("cat a", text)
        for p in brief.folder().glob("o-*.log"):
            p.unlink()
        self.assertIsNone(self.fire("cat a", text))

    def test_what_the_client_already_put_aside(self):
        kept = self.root / "whole.txt"
        kept.write_text(self.long("the end"))
        out = self.fire("cat a", "step 0", persistedOutputPath=str(kept), persistedOutputSize=9)
        self.assertIn("the end", out["stdout"])
        self.assertNotIn("persistedOutputPath", out)

    def test_errors_are_not_lost(self):
        out = self.fire("make", self.long(), stderr="Segmentation fault")
        self.assertIn("Segmentation fault", out["stdout"])

    def test_it_is_never_in_the_way(self):
        for raw in (b"", b"{", b"[]", b"null", b'{"tool_input": 3}', b'{"tool_response": {}}'):
            with redirect_stdout(io.StringIO()) as said:
                brief.hook(raw)
            self.assertEqual(said.getvalue(), "")
        with patch("s2.brief.store", side_effect=OSError):
            self.assertIsNone(self.fire("make", self.long()))
        self.fire("make", self.long())
        for p in brief.folder().glob("seen-*"):
            p.write_text("{")
        self.assertIsNotNone(self.fire("make", self.long()))

    def test_old_outputs_are_not_kept(self):
        self.fire("make", self.long())
        for p in brief.folder().iterdir():
            os.utime(p, (1, 1))
        brief.forget({})
        self.assertEqual(list(brief.folder().iterdir()), [])


class LastResort(Fresh):
    def ask(self, kind):
        with redirect_stdout(io.StringIO()) as said:
            jobs.gate(json.dumps({"tool_input": {"subagent_type": kind}}).encode())
        if not said.getvalue():
            return "go on"
        return json.loads(said.getvalue())["hookSpecificOutput"]["permissionDecision"]

    def test_our_agents_need_an_assignment(self):
        self.assertEqual([self.ask(k) for k in jobs.STAGE], ["deny", "deny"])
        ident = self.task()
        self.assertEqual(self.ask("s2-executor"), "deny")
        jobs.delegate(ident)
        self.assertEqual([self.ask(k) for k in jobs.STAGE], ["go on", "deny"])
        jobs.deliver(ident, self.dest)
        self.assertEqual([self.ask(k) for k in jobs.STAGE], ["deny", "go on"])

    def test_the_agents_of_the_person_are_theirs(self):
        self.assertEqual(self.ask("Explore"), "go on")
        for raw in (b"", b"[]", b"{"):
            with redirect_stdout(io.StringIO()) as said:
                jobs.gate(raw)
            self.assertEqual(said.getvalue(), "")


class Rules(unittest.TestCase):
    def test_the_client_is_configured(self):
        data = json.loads((ROOT / ".claude/settings.json").read_text())
        ask, deny = data["permissions"]["ask"], data["permissions"]["deny"]
        for rule in ("git push *", "gh pr merge *", "terraform destroy *", "rm -rf *", "bash"):
            self.assertIn(f"Bash({rule})", ask)
        self.assertIn("Bash(git push * --force *)", deny)
        self.assertFalse(any("lease" in rule for rule in deny))
        self.assertIn("brief --hook", json.dumps(data["hooks"]["PostToolUse"]))
        self.assertNotIn("Agent", deny)
        for event in ("PreToolUse", "PostToolUse"):
            self.assertIn("memory gate", json.dumps(data["hooks"][event]))


if __name__ == "__main__":
    unittest.main()
