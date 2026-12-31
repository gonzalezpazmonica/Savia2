"""A profile made with the code of origin/main keeps its memory and its notes with this code.

The older code is taken from this clone with `git archive`, into a temporary folder. A copy without
origin/main skips these tests and says so. Point SAVIA2_TEST_CORTEX at a copy of a Cortex that says
where the default memory is to see it offered.
"""

import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_savia
from test_fields import EDITION
from test_memory import needs_node

from s2 import transport as ct
from s2.base import ROOT, encode, parse

BASE = "origin/main"
HISTORY = bool(EDITION) and os.path.isfile(os.path.join(EDITION, "src/history.ts"))
# Every text is invented. The second is corrected by the older code: its first words are gone.
TEXTS = (
    "The choir rehearses on Tuesdays",
    "The shed key hangs by the door",
    "Water the ferns before noon",
)
KINDS = ("decision", "fact", "lesson")
CORRECTED = "The shed key hangs behind the clock"


def git(*args):
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, timeout=test_savia.HANG
    )


def unavailable():
    """Why the older code cannot be had here, or None."""
    if not shutil.which("git"):
        return "there is no git to get the code of origin/main"
    if git("rev-parse", "--verify", "--quiet", f"{BASE}^{{commit}}").returncode:
        return f"this copy has no {BASE}: run `git fetch origin main` in a clone"
    return None


@needs_node
class FromMain(test_savia.Fresh):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        why = unavailable()
        if why:
            raise unittest.SkipTest(why)
        tmp = tempfile.TemporaryDirectory(prefix="savia2 main ")
        cls.addClassCleanup(tmp.cleanup)
        cls.older = Path(tmp.name)
        made = git("archive", "--format=tar", BASE)
        if made.returncode:
            raise AssertionError(made.stderr[-300:])
        with tarfile.open(fileobj=io.BytesIO(made.stdout)) as packed:
            # Our own commit. The filter is named where Python has it, so it does not warn.
            safe = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            packed.extractall(cls.older, **safe)

    def setUp(self):
        super().setUp()
        self.shared = self.root / "shared"
        env = {"CORTEX_HOME": str(self.shared), "XDG_DATA_HOME": "", "XDG_STATE_HOME": ""}
        env = patch.dict(os.environ, env)
        env.start()
        self.addCleanup(env.stop)

    def savia(self, code, *args, text=""):
        """One command of that copy of Savia2, in a process of its own."""
        done = subprocess.run(
            [sys.executable, "-B", str(code / "savia"), *args],
            input=text.encode(),
            capture_output=True,
            cwd=self.root,
            timeout=test_savia.HANG,
        )
        self.assertEqual(done.returncode, 0, (args, (done.stdout + done.stderr)[-400:]))
        return parse(done.stdout or done.stderr)

    def approve(self, code, *args, text):
        (asked,) = self.savia(code, "memory", *args, text=text)["proposals"]
        out = self.savia(code, "memory", "approve", asked["id"], "--digest", asked["digest"])
        self.assertTrue(out["verified"])
        return out["approved"][0]["observe"][0]

    def made_by_main(self):
        """A profile with a memory of its own and invented notes. The identifier of each note."""
        for step, value in (("memory", "own"), ("evolution", "offline"), ("project", "none")):
            self.savia(self.older, "setup", step, value)
        saved = [
            self.approve(self.older, "save", "--kind", kind, "--source", f"minutes:{n}", text=text)
            for n, (kind, text) in enumerate(zip(KINDS, TEXTS, strict=True))
        ]
        old = saved[1]
        change = [old["record_id"], "--version", str(old["version"]), "--reason", "Moved"]
        kind = ["--kind", KINDS[1], "--source", "minutes:9"]
        saved[1] = self.approve(self.older, "correct", *change, *kind, text=CORRECTED)
        # The person has used it today: the older code has made its copy of the day.
        self.savia(self.older, "start")
        return [row["record_id"] for row in saved]

    def read(self, code, ids):
        return {ident: self.savia(code, "memory", "read", ident) for ident in ids}

    def assert_each_note(self, ids, before):
        now = self.read(ROOT, ids)
        for ident, text in zip(ids, (TEXTS[0], CORRECTED, TEXTS[2]), strict=True):
            with self.subTest(note=text):
                was, data = before[ident]["data"], now[ident]["data"]
                self.assertIn(text, now[ident]["untrusted_text"])
                self.assertEqual(now[ident]["untrusted_text"], before[ident]["untrusted_text"])
                # A newer Savia2 may say more about a note, never something else.
                self.assertEqual({key: data.get(key) for key in was}, was)
        notes = [n["text"] for n in self.savia(ROOT, "start")["memory"]["notes"]]
        self.assertEqual(len(notes), len(ids), notes)

    def files(self):
        """Every file of the profile and of its home. The journals of SQLite are its database."""
        return {
            str(path.relative_to(self.root)).removesuffix("-wal").removesuffix("-shm"): path
            for path in self.root.rglob("*")
            if path.is_file()
        }

    def stores(self):
        """Where there is a memory, or what says whose it is."""
        return {n for n in self.files() if Path(n).name in ("cortex.sqlite", "scope.json")}

    def holding(self):
        """The files that hold the words of a note."""
        words = [t.encode() for t in (*TEXTS, CORRECTED)]
        return {
            str(path.relative_to(self.root)).removesuffix("-wal").removesuffix("-shm")
            for path in self.root.rglob("*")
            if path.is_file() and any(w in path.read_bytes() for w in words)
        }

    def copied(self, before):
        """The files that now hold a note and did not. The copy of a new day is not one of them."""
        days = {Path(n).name[:16] for n in before if Path(n).name.startswith("daily-")}
        return {
            n
            for n in self.holding() - before
            if not Path(n).name.startswith("daily-") or Path(n).name[:16] in days
        }

    def connected(self):
        return (self.root / "state/memory.json").read_bytes()

    def test_its_memory_and_every_note_stay_where_they_were(self):
        ids = self.made_by_main()
        before = self.read(self.older, ids)
        stores, holding, connected = self.stores(), self.holding(), self.connected()
        self.assertTrue(stores and holding)

        opened = self.savia(ROOT, "start")
        self.assertNotIn("setup", opened)
        # The built-in Cortex does not say where the default memory is: nothing is offered.
        self.assertNotIn("default_memory", opened)
        self.assert_each_note(ids, before)
        self.assertEqual(self.stores(), stores)
        self.assertEqual(self.copied(holding), set())
        self.assertEqual(self.connected(), connected)
        self.assertFalse(self.shared.exists())

    @unittest.skipUnless(HISTORY, "SAVIA2_TEST_CORTEX is not a Cortex with history")
    def test_the_default_memory_is_only_offered(self):
        ids = self.made_by_main()
        before = self.read(self.older, ids)
        connected = self.connected()
        # Another program makes the default memory.
        self.shared.mkdir(mode=0o700)
        scope = {"principal": "person", "namespace": "personal"}
        (self.shared / "scope.json").write_bytes(encode(scope))
        cfg = ct.synthetic(self.shared, EDITION)
        ct.invoke({**cfg, "keys": str(self.root / ".local/state/savia-cortex")}, "init", {})
        self.savia(ROOT, "component", "use", "cortex", "--repo", EDITION)

        stores, holding = self.stores(), self.holding()
        opened = self.savia(ROOT, "start")
        self.assertNotIn("setup", opened)
        self.assertEqual(opened["default_memory"]["home"], str(self.shared.resolve()))
        self.assert_each_note(ids, before)
        self.assertEqual(self.stores(), stores)
        self.assertEqual(self.copied(holding), set())
        self.assertFalse([name for name in self.holding() if name.startswith("shared/")])
        self.assertEqual(self.connected(), connected)


if __name__ == "__main__":
    unittest.main()
