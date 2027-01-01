"""Burning tokens is the last resort: tools are found, kept, used and trusted for what they check."""

import json
import os
import subprocess
import time
import unittest
from unittest.mock import patch

from test_memory import needs_node
from test_open_catalog import Clone, card
from test_savia import HANG, Fresh, must, saved

from s2 import brief, kept, projects, setup, start, ways
from s2 import jobs as j
from s2 import memory as mem
from s2.base import ROOT, Stop, home, read, save, sha

ROWS = """#!/usr/bin/env python3
import csv, sys
print(sum(1 for _ in csv.reader(open(sys.argv[1]))) - 1)
"""


def alive(pid):
    """Whether a process still runs. One that ended and waits to be reaped does not."""
    done = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, timeout=HANG)
    return done.stdout.strip()[:1] not in (b"", b"Z")


class Bench(Fresh):
    def setUp(self):
        super().setUp()
        self.repo = self.root / "shop"
        self.repo.mkdir()
        (self.root / "dome").mkdir()
        self.choose()
        projects.add("shop", [self.repo])
        self.on = patch.dict(os.environ, {"SAVIA2_PROJECT": "shop"})
        self.on.start()
        self.addCleanup(self.on.stop)
        (self.repo / "x.csv").write_text("a,b\n1,2\n3,4\n")
        for args in (["init", "-q"], ["add", "."]):
            subprocess.run(["git", *args], cwd=self.repo, check=True)

    def choose(self):
        setup.answer("memory", f"dome:{self.root / 'dome'}")

    def keep(self, text=ROWS, ident="csv-rows", does="Count data rows in a csv file", **kw):
        file = self.root / "script"
        file.write_text(text)
        kw.setdefault("sample", ["x.csv"])
        return kept.keep(ident, file, does, **kw)


class Kept(Bench):
    def test_solved_once_and_free_from_then_on(self):
        self.assertNotIn("tools", ways.how("count the rows of a csv"))
        done = self.keep()
        self.assertTrue(done["rehearsed"])
        self.assertEqual(done["in_memory"], "saved")
        self.assertIn("csv-rows", ways.how("count the rows of a csv")["tools"][0]["run"])
        out = kept.use("csv-rows", ["x.csv"])
        self.assertEqual((out["passed"], out["output"]), (True, "2"))
        self.assertIn("csv-rows", start.start()["your_tools"])
        self.assertEqual(brief.economy()["uses"], {"csv-rows": 1})
        self.assertFalse(kept.use("csv-rows", ["missing.csv"])["passed"])

    def test_another_computer_recovers_it_after_seeing_it(self):
        digest = self.keep()["digest"]
        (home() / "tools").rename(self.root / "lost")
        self.assertRaises(Stop, kept.use, "csv-rows", ["x.csv"])
        self.assertIn("recover", ways.how("count the rows of a csv"))
        self.assertEqual(kept.listing()["in_memory"][0]["name"], "csv-rows")
        shown = kept.recover("csv-rows")
        self.assertEqual((shown["digest"], shown["script_without_authority"]), (digest, ROWS))
        self.assertRaises(Stop, kept.use, "csv-rows", ["x.csv"])
        self.assertRaises(Stop, kept.recover, "csv-rows", "0" * 64)
        kept.recover("csv-rows", digest)
        self.assertEqual(kept.use("csv-rows", ["x.csv"])["output"], "2")

    def test_a_newer_edition_replaces_and_dropping_forgets(self):
        self.keep()
        self.keep(ROWS + "print('two')\n")
        self.assertEqual(len(kept.notes("shop", "csv-rows")), 1)
        self.assertIn("two", kept.use("csv-rows", ["x.csv"])["output"])
        kept.drop("csv-rows", "Not needed")
        self.assertEqual(kept.listing(), {"tools": []})

    def test_what_is_not_a_tool_is_not_kept(self):
        sh = "#!/bin/sh\n"
        for why, text in {
            "interpreter": "print(1)",
            "two different": sh + "date +%N\n",
            "fails": sh + "exit 3\n",
            "changed": sh + "echo x >> new.txt\n",
        }.items():
            with self.subTest(why), self.assertRaisesRegex(Stop, why):
                self.keep(text)
        self.assertEqual(kept.table("shop"), {})

    def test_changing_things_needs_a_word_every_time(self):
        out = self.keep("#!/bin/sh\necho x >> new.txt\n", "note", "Add a note", changes=True)
        self.assertFalse(out["rehearsed"])
        self.assertFalse((self.repo / "new.txt").exists())
        self.assertRaises(Stop, kept.use, "note")
        self.cli("tool", "use", "note", rc=2)
        self.assertTrue(self.cli("tool", "use", "note", "--write")["passed"])
        (self.repo / "new.txt").unlink()
        self.assertTrue(kept.use("note", write=True)["passed"])
        self.assertTrue((self.repo / "new.txt").exists())

    def test_an_altered_tool_does_not_run(self):
        self.keep()
        path = home() / "tools/shop/csv-rows.json"
        save(path, {**read(path), "script": "#!/bin/sh\ntouch ran\n"})
        with self.assertRaisesRegex(Stop, "altered"):
            kept.use("csv-rows", ["x.csv"])
        self.assertNotIn("your_tools", start.start())

    def test_an_altered_note_is_not_recovered(self):
        card = {"name": "bad", "does": "x", "script": "#!/bin/sh\n", "digest": "0" * 64}
        card.update(changes=False, sample=[])
        for text in (json.dumps(card), "{", "[]", ""):
            note = {"text": f"[project:shop] [tool:bad] x\n{text}", "source": "t"}
            saved([note])
            self.assertRaises((Stop, ValueError, IndexError), kept.recover, "bad")
            for row in kept.notes("shop", "bad"):
                must(mem.change([], row["record_id"], row["version"], "test"))

    def test_secrets_stay_out_and_arguments_are_not_commands(self):
        self.keep('#!/bin/sh\nenv | grep -c hush\necho "$1"\n', "look", "Look", sample=["a"])
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "hush", "GH_TOKEN": "hush"}):
            out = kept.use("look", ["$(touch ran); touch ran"])
        self.assertEqual(out["output"].split("\n")[0], "0")
        self.assertIn("$(touch ran)", out["output"])
        self.assertFalse((self.repo / "ran").exists())

    def test_a_tool_that_does_not_end_is_cut_with_its_children(self):
        self.keep(
            '#!/bin/sh\n[ -n "$1" ] || { (sleep 20; touch late) & echo $! > child; }\n'
            "sleep ${1:-60}\n",
            "slow",
            "Wait",
            sample=["0"],
        )
        with patch.object(kept, "SECONDS", 1), self.assertRaises(subprocess.TimeoutExpired):
            kept.use("slow")
        # Look once the child is gone: killed with its parent, or ended after writing.
        if (self.repo / "child").exists():
            child = int((self.repo / "child").read_text())
            end = time.monotonic() + HANG
            while alive(child) and time.monotonic() < end:
                time.sleep(0.01)
            self.assertFalse(alive(child))
        self.assertFalse((self.repo / "late").exists())

    def test_projects_do_not_share_unless_asked(self):
        self.keep()
        self.keep(ident="all-rows", shared=True, where=str(self.repo))
        other = self.root / "other"
        other.mkdir()
        projects.add("other", [other])
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "other"}):
            self.assertEqual(list(kept.table("other")), ["all-rows"])
            self.assertNotIn("in_memory", kept.listing())
            self.assertRaises(Stop, kept.recover, "csv-rows")
        self.assertRaises(Stop, kept.use, "csv-rows", ["x.csv"], where=str(other))

    def test_the_memory_is_away(self):
        with patch("s2.transport.invoke", side_effect=Stop("away")):
            self.assertEqual(self.keep()["in_memory"], "waiting")
            self.assertEqual(kept.use("csv-rows", ["x.csv"])["output"], "2")
            self.assertIn("tools", ways.how("count the rows of a csv"))
        mem.flush()
        self.assertEqual(len(kept.notes("shop", "csv-rows")), 1)

    def test_scripts_do_not_hide_notes_at_the_start(self):
        self.keep()
        saved([{"text": "We use euros", "source": "t"}])
        self.assertEqual(
            [n["text"] for n in mem.recall()["notes"]], ["[project:shop] We use euros"]
        )


@needs_node
class KeptInCortex(Kept):
    def choose(self):
        setup.answer("memory", "own")


DOUBLE = """#!/usr/bin/env python3
import sys
print(open(sys.argv[1]).read().strip() * 2)
"""


class Catalogue(Clone):
    """A tool of the catalogue: found, rehearsed against its author's output, kept and followed."""

    def setUp(self):
        super().setUp()
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")
        self.tool(DOUBLE)
        self.connect(policy="follow")

    def tool(self, code, expected="abab\n", **extra):
        ident = "double-text"
        folder = self.repo / "capabilities/x/y" / ident
        (folder / "sample").mkdir(parents=True, exist_ok=True)
        for f, body in {"tool.py": code, "expected.txt": expected, "sample/in.txt": "ab"}.items():
            (folder / f).write_text(body)
        row = {
            "usage": "FILE",
            "sample": ["in.txt"],
            "file": "tool.py",
            "sha256": sha(code.encode()),
            "expected": sha(expected.encode()),
        }
        self.caps = [c for c in self.caps if c["id"] != ident]
        self.caps.append(
            card(
                ident,
                kind="tool",
                name="Double text",
                purpose="Doubles the text of a file. Use it to repeat words.",
                locales={"es": {"name": "Duplicar texto", "purpose": "Duplica un texto."}},
                tool={**row, **extra},
                entries=["expected.txt", "sample/in.txt", "tool.py"],
            )
        )
        self.index()

    def bring(self):
        ask = kept.bring("double-text")["next"].split()
        return kept.bring(ask[3], ask[5])

    def test_found_approved_once_and_used(self):
        for intent in ("double the text", "duplicar un texto"):
            offered = ways.how(intent)["catalogue"][0]["run"]
            self.assertIn("tool bring double-text --digest", offered)
        self.assertNotIn("catalogue", ways.how("repeat the contract"))
        self.assertRaises(Stop, kept.use, "double-text", ["in.txt"])
        self.cli(*offered.split()[1:])
        self.assertIn("double-text", ways.how("double the text")["tools"][0]["run"])
        self.assertNotIn("catalogue", ways.how("double the text"))
        (self.root / "in.txt").write_text("xy")
        out = self.cli("tool", "use", "double-text", "--where", str(self.root), "--", "in.txt")
        self.assertEqual(out["output"], "xyxy")
        self.assertEqual(
            self.cli("tool", "drop", "double-text", "--reason", "x")["dropped"][:6], "double"
        )

    def test_a_promise_that_is_not_kept(self):
        for code, expected in ((DOUBLE, "other\n"), (DOUBLE + "sys.exit(1)\n", "abab\n")):
            self.tool(code, expected)
            with self.assertRaisesRegex(Stop, "promises"):
                self.bring()
        self.tool(DOUBLE, sha256="0" * 64)
        self.assertRaisesRegex(Stop, "declares", kept.bring, "double-text")
        self.tool(DOUBLE)
        for digest in ("", "0" * 16, sha(DOUBLE.encode())[:8]):
            self.assertRaises(Stop, kept.bring, "double-text", digest)
        self.assertEqual(kept.table(), {})

    def test_a_newer_edition_is_offered_and_a_withdrawn_one_stops(self):
        self.bring()
        self.tool(DOUBLE + "# faster\n")
        self.assertIn("bring", ways.how("double the text")["tools"][0]["newer"])
        self.assertIn("newer", kept.listing()["tools"][0])
        (self.root / "in.txt").write_text("xy")
        self.assertTrue(kept.use("double-text", ["in.txt"], where=str(self.root))["passed"])
        self.bring()
        self.assertNotIn("newer", kept.listing()["tools"][0])
        self.caps = [c for c in self.caps if c["id"] != "double-text"]
        self.index()
        self.assertTrue(kept.listing()["tools"][0]["withdrawn"])
        self.assertNotIn("tools", ways.how("double the text"))
        self.assertRaisesRegex(Stop, "withdrawn", kept.use, "double-text", ["in.txt"])

    def test_yours_is_not_replaced_and_it_is_not_a_method(self):
        file = self.root / "mine"
        file.write_text("#!/bin/sh\necho mine\n")
        kept.keep("double-text", file, "Mine", shared=True)
        self.assertRaisesRegex(Stop, "have a tool", self.bring)
        self.assertRaisesRegex(Stop, "tool bring", self.order, "double-text")
        self.assertRaises(Stop, kept.bring, "demo-method")

    def test_odd_cards_do_not_stop_the_search(self):
        self.tool(DOUBLE, file="../../../etc/passwd")
        self.assertRaises(Stop, kept.bring, "double-text")
        self.caps[-1]["tool"] = 3
        self.index()
        self.assertTrue(ways.how("double the text")["next"])
        self.assertRaises(Stop, kept.bring, "double-text")


class Ways(Bench):
    def test_the_project_declares_its_tasks(self):
        (self.repo / "package.json").write_text(
            '{"scripts": {"test": "vitest", "x; rm -rf /": "bad", "n": 3}}'
        )
        (self.repo / "pnpm-lock.yaml").touch()
        (self.repo / "Makefile").write_text("V := 1\ndeploy: web ## Publish the web\n\ttrue\n")
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts/orders.sh").write_text("#!/bin/sh\n# Count open orders\n")
        (self.repo / "Shop.sln").touch()
        for intent, run in {
            "run the tests": "pnpm run test",
            "publish the web": "make deploy",
            "count open orders": "scripts/orders.sh",
            "build": "dotnet build",
        }.items():
            self.assertEqual(ways.how(intent)["tools"][0]["run"], run)
        self.assertNotIn("rm -rf", str(ways.tasks_of(self.repo)))
        self.assertNotIn("V", ways.tasks_of(self.repo))

    def test_odd_files_do_not_stop_it(self):
        for text in ("{", "[]", '{"scripts": 3}', "[" * 100000):
            (self.repo / "package.json").write_text(text)
            self.assertEqual(ways.tasks_of(self.repo), {})
        os.mkfifo(self.repo / "Makefile")
        self.assertEqual(ways.tasks_of(self.repo), {})

    def test_only_installed_programs(self):
        with patch("shutil.which", return_value=None):
            self.assertNotIn("programs", ways.how("filter a json file"))
        with patch("shutil.which", side_effect=lambda x: x == "jq"):
            self.assertEqual(ways.how("filter a json file")["programs"][0]["with"], "jq")

    def test_a_method_is_the_last_thing_offered(self):
        self.assertIn("methods", ways.how("meeting agreements"))
        self.keep(ident="agreements", does="Extract meeting agreements")
        self.assertNotIn("methods", ways.how("meeting agreements"))


class Brief(Fresh):
    def test_what_fits_is_never_touched(self):
        text = "1\n2\n2\n30"
        self.assertEqual(brief.condense(text), (text, False))

    def test_trouble_survives_and_the_rest_can_be_read(self):
        rows = [f"step {i}" for i in range(9000)]
        rows[4000] = "\x1b[31mERROR in checkout\x1b[0m"
        out = brief.report("\n".join([*rows, "0 errors", "done"]).encode())
        self.assertLess(len(out["output"]), 2000)
        self.assertIn("4001: ERROR in checkout", out["output"])
        self.assertIn("done", out["output"])
        ident = out["whole"]["id"]
        self.assertEqual(brief.look(ident, find="step 7123")["output"], "7124: step 7123")
        page = brief.look(ident, start=5)
        self.assertTrue(page["output"].startswith("5: step 4\n"))
        self.assertGreater(page["next"], 5)
        self.assertRaises(Stop, brief.look, "../../etc/passwd")

    def test_only_the_last_outputs_are_kept(self):
        for i in range(brief.KEPT + 3):
            brief.report(f"{i} word\n".encode() * 900)
        self.assertEqual(len(list(brief.folder().iterdir())), brief.KEPT)

    def test_the_result_of_the_command_is_kept(self):
        self.assertTrue(self.cli("brief", raw=b"fine\nexit=0\n")["passed"])
        self.assertFalse(self.cli("brief", raw=b"bad\nexit=2\n", rc=3)["passed"])
        self.assertNotIn("passed", self.cli("brief", raw=b"fine\n"))

    def test_the_count_says_nothing_of_the_work(self):
        self.cli("brief", raw=b"private words\n")
        save(home() / "x.json", {})
        with (home() / "economy.jsonl").open("a") as f:
            f.write("{broken\n[]\n")
        self.assertNotIn("private", (home() / "economy.jsonl").read_text())
        self.assertGreater(brief.economy()["output"]["bytes"], 0)


class LastResort(Bench):
    def order(self, *criteria, **kw):
        return j.create("meeting-agreements", "Minutes of the board", criteria, **kw)["id"]

    def test_a_model_is_not_paid_for_what_a_tool_does(self):
        self.keep()
        ask = ("meeting-agreements", "Count the rows of a csv", ["A number"])
        with self.assertRaisesRegex(Stop, "csv-rows"):
            j.create(*ask)
        self.assertTrue(j.create(*ask, because="The file has no fixed format")["id"])

    def test_tools_decide_what_they_can(self):
        check = '#!/bin/sh\ngrep -q Proof "$1" && echo found\n'
        (self.repo / "ok.md").write_text("Proof")
        self.keep(check, "has-proof", "Check that there is a proof", sample=["ok.md"])
        ident = self.order("Has a proof", checks=["c1=has-proof"])
        j.delegate(ident)
        out = j.deliver(ident, self.dest)
        self.assertEqual(out["review"]["state"], "reviewed")
        self.assertIn("tools", out["review"]["assurance"])
        self.assertEqual(brief.economy()["assignments_to_a_model"], 1)

        ident = self.order("Has a proof", "Is fair", checks=["c1=has-proof"])
        j.delegate(ident)
        out = j.deliver(ident, self.dest)
        self.assertEqual(out["left_for_a_reviewer"], ["c2"])
        self.assertRaises(Stop, j.review, ident, out["sha256"], "ana", [])
        self.assertRaises(Stop, j.review, ident, out["sha256"], "ana", ["c1=me instead"])
        self.assertEqual(j.review(ident, out["sha256"], "ana", ["c2=Line 1"])["state"], "reviewed")

        self.dest.write_text("Nothing")
        ident = self.order("Has a proof", "Is fair", checks=["c1=has-proof"])
        j.delegate(ident)
        self.assertEqual(j.deliver(ident, self.dest)["review"]["state"], "refuted")

    def test_a_check_that_changed_does_not_decide(self):
        self.keep("#!/bin/sh\nexit 0\n", "fine", "Check", sample=[])
        self.keep("#!/bin/sh\nexit 0\n", "sends", "Send", changes=True)
        ident = self.order("Good", checks=["c1=fine"])
        self.assertRaises(Stop, self.order, "Good", checks=["c1=sends"])
        self.assertRaises(Stop, self.order, "Good", checks=["c9=fine"])
        j.delegate(ident)
        self.keep("#!/bin/sh\ntrue\n", "fine", "Check", sample=[])
        self.assertRaises(Stop, j.deliver, ident, self.dest)
        self.assertRaises(Stop, j.deliver, ident, self.dest)
        sha = j.load(ident)["delivery"]["sha256"]
        for who in ("ana", j.CHECKER):
            self.assertRaises(Stop, j.review, ident, sha, who, ["c1=Trust me"])

    def test_nobody_signs_as_the_tools(self):
        ident = self.order("Good")
        self.assertRaises(Stop, j.delegate, ident, j.CHECKER)
        j.delegate(ident)
        sha = j.deliver(ident, self.dest)["sha256"]
        self.assertRaises(Stop, j.review, ident, sha, j.CHECKER, ["c1=Trust me"])

    def test_the_client_asks_before_a_script_is_kept(self):
        asked = json.loads((ROOT / ".claude/settings.json").read_text())["permissions"]["ask"]
        for part in ("tool keep", "recover * --digest", "bring * --digest", "--write"):
            self.assertTrue(any(part in rule for rule in asked))


if __name__ == "__main__":
    unittest.main()
