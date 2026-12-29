"""What fails, lies or attacks from outside: sources, copies, servers and damaged files."""

import importlib.util
import json
import marshal
import os
import struct
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from test_memory import needs_node
from test_open_catalog import Clone
from test_savia import Fresh, saved, yes

from s2 import brains, components, dome, mcp, proposals, setup, start
from s2 import catalog as cat
from s2 import jobs as j
from s2 import memory as mem
from s2 import transport as ct
from s2.base import Stop, home, line, save

SERVER = str(Path(__file__).with_name("hostile_mcp.py"))


class Sources(Fresh):
    def test_an_address_is_never_an_option_or_a_command(self):
        mark = self.root / "ran"
        for url in (
            f"--upload-pack=touch {mark};false",
            f"ext::sh -c touch% {mark}",
            f"ssh://-oProxyCommand=touch%20{mark}/x",
            "git@h:-x",
            "http://example.org/x",
            "/etc",
            "",
        ):
            with self.subTest(url), self.assertRaises(Stop):
                components.address(url)
        out = components.update(["catalog"], url=f"--upload-pack=touch {mark};false")
        self.assertFalse(out["catalog"]["updated"])
        self.assertFalse(mark.exists())
        for url in ("https://github.com/a/b", "ssh://git@h/a", "git@github.com:a/b", "file:///x"):
            self.assertEqual(components.address(url), url)

    def test_the_git_command_that_calls_us_does_not_leak(self):
        with patch.dict(os.environ, {"GIT_DIR": str(self.root / "other")}):
            made = self.root / "made"
            components.git("init", "-q", "--bare", made)
        self.assertTrue((made / "HEAD").is_file())
        self.assertFalse((self.root / "other").exists())


class Copies(Clone):
    def test_compiled_code_is_ignored(self):
        self.connect()
        source, mark = self.repo / "tools/taxonomy.py", self.root / "ran"
        info = source.stat()
        text = source.read_text() + f"\nopen({str(mark)!r}, 'w')\n"
        target = Path(importlib.util.cache_from_source(str(source)))
        target.parent.mkdir(exist_ok=True)
        head = struct.pack("<III", 0, int(info.st_mtime), info.st_size)
        code = marshal.dumps(compile(text, str(source), "exec"))
        target.write_bytes(importlib.util.MAGIC_NUMBER + head + code)
        self.assertTrue(cat.search("parsley")["results"])
        self.assertFalse(mark.exists())

    def test_a_folder_slipped_in_is_noticed(self):
        self.connect()
        (self.repo / "tools/json").mkdir()
        (self.repo / "tools/json/__init__.py").write_text("")
        self.assertRaises(Stop, cat.search, "parsley")


class Servers(Fresh):
    def connect(self, mode):
        brain = {"kind": "dome", "path": None, "dome": None, "read_only": False}
        brain["command"] = [sys.executable, SERVER, mode]
        save(home() / "memory.json", {"default": "main", "brains": {"main": brain}})

    def test_the_session_opens_and_the_note_waits(self):
        for mode in "silent endless deaf array null list paths odd deep".split():
            with self.subTest(mode), patch.object(mcp, "PATIENCE", 1):
                self.connect(mode)
                out = yes(mem.remember([{"text": "x" * 60000 + mode, "source": "test"}]))
                self.assertTrue(out["queued"])
                began = time.monotonic()
                self.assertIn(start.start()["memory"]["state"], ("available", "blocked"))
                self.assertLess(time.monotonic() - began, 20)
                self.assertEqual(len(list((home() / mem.OUTBOX).glob("*.json"))), 1)
                for p in (home() / mem.OUTBOX).glob("*.json"):
                    p.unlink()

    def test_names_from_a_server_stay_inside(self):
        hits = [{"path": p} for p in ("../x.md", "/etc/x.md", "-x.md", 5, "a/b.md", "a.txt")]
        self.assertEqual(dome.names([*hits, None, 3]), ["a/b.md"])


class Damage(Fresh):
    """Any private file can break. The session opens, the note is kept and the setup repairs."""

    BAD = (b"", b"{", b"[]", b"null", b"7", b'{"a":1}', b"\xff\xfe")

    def check(self):
        out = start.start()
        self.assertIn(out["memory"]["state"], ("available", "blocked"))
        start.doctor()
        done = mem.remember([{"text": "Kept whatever happens", "source": "test"}])
        (row,) = done["proposals"]
        if "blocked" in row:
            # Its project cannot be read, so its text is not final. It waits without a digest.
            self.assertIn(row["id"], [r["id"] for r in proposals.waiting()])
            return
        note = yes(done)
        self.assertTrue(note["verified"] or note["queued"])

    def test_configuration(self):
        (self.root / "dome").mkdir()
        for name in (
            "memory.json",
            "projects.json",
            "components.json",
            "setup.json",
            "catalog.json",
        ):
            for bad in self.BAD:
                with self.subTest(name, bad=bad):
                    setup.answer("memory", f"dome:{self.root / 'dome'}")
                    path = home() / name
                    path.write_bytes(bad)
                    path.chmod(0o600)
                    self.check()
                    path.unlink(missing_ok=True)

    def test_a_task_does_not_hide_the_rest(self):
        good = self.task()
        bad = home() / "tasks/t-000000000000.json"
        save(bad, [])
        self.assertEqual([t["id"] for t in j.pending()], [good])
        self.assertIn(bad.stem, str(start.start()["problems"]))

    def test_a_note_in_the_outbox_does_not_block_the_rest(self):
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")
        with patch("s2.transport.invoke", side_effect=Stop("away")):
            yes(mem.remember([{"text": "Good", "source": "test"}]))
        save(home() / mem.OUTBOX / "0.json", 7)
        self.assertEqual(mem.flush()["delivered"], 1)
        self.assertEqual(len(list((home() / mem.OUTBOX).glob("*.damaged"))), 1)

    def test_a_note_without_configuration_reaches_its_project(self):
        repo = self.root / "repo"
        repo.mkdir()
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")
        from s2 import projects

        projects.add("alpha", [repo], None)
        table = (home() / "projects.json").read_bytes()
        (home() / "projects.json").write_bytes(b"{")
        with patch("os.getcwd", return_value=str(repo)):
            (row,) = mem.remember([{"text": "Of alpha", "source": "test"}])["proposals"]
            self.assertNotIn("digest", row)
        (home() / "projects.json").write_bytes(table)
        yes(proposals.pending())
        self.assertEqual(mem.recall()["notes"], [])
        with patch.dict(os.environ, {"SAVIA2_PROJECT": "alpha"}):
            self.assertIn("[project:alpha]", mem.recall("alpha")["notes"][0]["text"])

    @needs_node
    def test_scope_and_key_of_cortex(self):
        setup.answer("memory", "own")
        saved([{"text": "Before", "source": "test"}])
        cfg = ct.configuration()
        key = home() / "receipts" / mem.space(cfg) / "key.json"
        for path in (Path(ct.paths(cfg)[0]), key):
            for bad in self.BAD:
                path.write_bytes(bad)
                out = saved([{"text": f"After {path.name} {bad}", "source": "test"}])
                self.assertTrue(out["verified"], out)
        self.assertTrue(mem.recall("before")["notes"])

    @needs_node
    def test_a_folder_with_odd_characters(self):
        odd = self.root / "a?b#c%20d"
        with patch.dict(os.environ, {"SAVIA2_HOME": str(odd)}):
            setup.answer("memory", "own")
            saved([{"text": "Inside", "source": "test"}])
            out = mem.raw_copy(ct.configuration(), odd / "copy.sqlite")
        self.assertEqual(out["records"], 1)


class Text(Fresh):
    def test_every_language_and_nothing_hidden(self):
        flag = "\U0001f3f4\U000e0067\U000e0062\U000e0065\U000e006e\U000e0067\U000e007f"
        for good in ("👩\u200d💻", "a\u00a0b", "a\u00adb", "مرحبا\u200f", "日本語", flag):
            self.assertEqual(line(good), good)
        for bad in ("a\0b", "a\x1b[2J", "a\x9bb", "a\u202eb", "a\u2066b", "a\U000e0041b", "\ud800"):
            with self.subTest(repr(bad)), self.assertRaises(Stop):
                line(bad)

    def test_only_ordinary_files_of_a_dome(self):
        folder = self.root / "dome"
        folder.mkdir()
        os.mkfifo(folder / "pipe.md")
        (folder / "real.md").write_text("parsley")
        setup.answer("memory", f"dome:{folder}")
        self.assertEqual(len(mem.recall("parsley")["notes"]), 1)
        self.assertTrue(brains.current())
        self.assertEqual(json.dumps(mem.recall()["notes"]), "[]")


if __name__ == "__main__":
    unittest.main()
