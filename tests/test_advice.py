"""What Savia2 advises when the memory fails. Advice must never cost data by mistake."""

import os
import shutil
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from test_savia import HANG, Fresh, must, saved

from s2 import memory as mem
from s2 import setup, start
from s2 import transport as ct
from s2.base import Refused, Stop

needs_node = unittest.skipUnless(start.probe(), "Node.js 22.16+ with SQLite FTS5 is needed")

HOLD = """
import sqlite3, sys
con = sqlite3.connect(sys.argv[1], isolation_level=None)
con.execute("BEGIN " + sys.argv[2])
print("held", flush=True)
sys.stdin.read()
"""

# A writer that dies with its changes still in the write-ahead log.
DIE = """
import os, sqlite3, sys
con = sqlite3.connect(sys.argv[1], isolation_level=None)
con.execute("PRAGMA wal_autocheckpoint=0")
con.execute("CREATE TABLE pending (x)")
os._exit(0)
"""


def said(code, detail=None, cfg=None):
    try:
        ct.fail(code, detail, cfg)
    except Stop as e:
        return str(e)
    raise AssertionError("fail must raise")


@needs_node
class RealDatabase(Fresh):
    def setUp(self):
        super().setUp()
        setup.answer("memory", "own")
        saved([{"text": "The kettle is red.", "source": "test"}])
        self.cfg = ct.configuration()
        self.db = Path(ct.paths(self.cfg)[1])

    def hold(self, mode):
        proc = subprocess.Popen(
            [sys.executable, "-I", "-c", HOLD, str(self.db), mode],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        self.addCleanup(proc.communicate)
        self.assertEqual(proc.stdout.readline(), b"held\n")

    def reason(self, op="search", args=None):
        with self.assertRaises(Stop) as caught:
            ct.invoke(self.cfg, op, args or {"query": "kettle", "limit": 3})
        return str(caught.exception)

    def assert_busy(self, text):
        self.assertIn("busy", text)
        self.assertIn("Repeat", text)
        self.assertNotIn("restore", text)

    def assert_restore(self, text):
        self.assertIn("./savia memory restore", text)
        self.assertIn("is lost", text)

    def test_a_locked_database_is_busy_when_read(self):
        self.hold("EXCLUSIVE")
        self.assert_busy(self.reason())

    def test_a_locked_database_is_busy_when_written(self):
        self.hold("IMMEDIATE")
        note = {
            "text": "The parsley is green.",
            "source_ref": "test",
            "observed_at": "2026-01-01T00:00:00.000Z",
            "idempotency_key": "k1",
        }
        body = {"schema_version": 1, "observe": [note], "retire": []}
        self.assert_busy(self.reason("batch", body))

    def test_a_truncated_database_advises_restore(self):
        os.truncate(self.db, self.db.stat().st_size // 2)
        self.assert_restore(self.reason())

    def test_a_file_that_is_not_sqlite_advises_restore(self):
        self.db.write_bytes(b"not a database " * 1000)
        self.assert_restore(self.reason())

    def test_a_healthy_database_has_no_known_cause_and_is_not_written(self):
        before = self.db.read_bytes(), self.db.stat().st_mtime_ns, sorted(self.db.parent.iterdir())
        text = said("UNAVAILABLE", cfg=self.cfg)
        self.assertIn("not known", text)
        self.assertNotIn("restore", text)
        after = self.db.read_bytes(), self.db.stat().st_mtime_ns, sorted(self.db.parent.iterdir())
        self.assertEqual(before, after)

    def test_a_missing_database_says_to_put_it_back(self):
        self.db.rename(self.db.with_name("elsewhere"))
        text = said("UNAVAILABLE", cfg=self.cfg)
        self.assertIn("DATABASE_MISSING", text)
        self.assertIn("Put it back", text)
        self.assert_restore(text)
        self.assertFalse(self.db.exists())
        with self.assertRaises(Stop) as caught:
            ct.configuration()
        self.assert_restore(str(caught.exception))

    def test_a_running_restore_is_waited_for(self):
        Path(f"{self.db}.restore-lock").write_text(f"{os.getpid()}\n")
        text = said("UNAVAILABLE", cfg=self.cfg)
        self.assertIn("RESTORE_IN_PROGRESS", text)
        self.assertNotIn("memory restore", text)

    def test_a_connected_cortex_is_not_told_to_use_savia_restore(self):
        self.db.write_bytes(b"not a database " * 1000)
        text = said("UNAVAILABLE", cfg={**self.cfg, "kind": "cortex"})
        self.assertNotIn("./savia memory restore", text)
        self.assertIn("is lost", text)

    def throwing(self, error):
        """What a local reading says when the Cortex inside fails with that error."""
        repo = self.root / "edition"
        shutil.copytree(ct.ENGINE, repo, dirs_exist_ok=True)
        store = repo / "src/store.ts"
        opening = "    // Fail closed before the caller's database file is opened or created.\n"
        source = (ct.ENGINE / "src/store.ts").read_text()
        self.assertIn(opening, source)
        thrown = "    throw Object.assign(new Error('x'), " + error + ");\n"
        store.write_text(source.replace(opening, thrown + opening))
        cmd = [*ct.node(), str(ct.LOCAL), str(repo / "src"), *ct.paths(self.cfg), "search"]
        args = b'{"query":"kettle","limit":3}'
        env = ct.environment(self.cfg)
        done = subprocess.run(cmd, input=args, env=env, capture_output=True, timeout=HANG)
        self.assertEqual((done.returncode, done.stdout), (1, b""))
        self.cfg["repo"] = str(repo)
        return done.stderr, self.reason()

    def test_the_reason_of_a_local_reading_reaches_the_advice(self):
        self.db.chmod(0o666)
        text = self.reason()
        self.assertIn("DATABASE_OPEN_TO_OTHERS", text)
        self.assertIn("chmod 600", text)

    def test_a_local_reading_shows_no_unknown_detail(self):
        for detail in ("'SOMETHING_NEW: /secret/path'", "7", "{secret: 1}", "null"):
            with self.subTest(detail):
                _, text = self.throwing("{code:'UNAVAILABLE', detail:" + detail + "}")
                self.assertIn("not known", text)
                self.assertNotIn("SOMETHING_NEW", text)
                self.assertNotIn("secret", text)

    def test_a_local_reading_without_detail_says_the_same_as_before(self):
        raw, text = self.throwing("{code:'NOT_FOUND'}")
        self.assertEqual(raw, b'{"error":"NOT_FOUND"}\n')
        self.assertEqual(text, "Cortex \u00b7 NOT_FOUND")

    def note(self, text):
        note = {
            "text": text,
            "source_ref": "test",
            "observed_at": "2026-01-01T00:00:00.000Z",
            "idempotency_key": "k" + text,
        }
        return {"schema_version": 1, "observe": [note], "retire": []}

    def withdraw_a_note(self):
        """Leaves a mark in the ledger, so that writing needs the key that made it."""
        out = ct.invoke(self.cfg, "batch", self.note("The parsley is green."))[0]
        must(mem.change([], out["observe"][0]["record_id"], 1, "No longer valid"))
        return Path(self.cfg["keys"]) / "withdrawal.key"

    def test_a_changed_key_is_added_and_no_line_is_removed(self):
        key = self.withdraw_a_note()
        first = key.read_text()
        other = "0" * 63 + "1\n"
        key.write_text(other)
        text = self.reason("batch", self.note("The kettle is new."))
        self.assertIn("WITHDRAWAL_KEY_CHANGED", text)
        self.assertIn("add", text)
        self.assertIn("keeping the lines it has", text)
        self.assertNotIn("copy", text)
        key.write_text(other + first)
        ct.invoke(self.cfg, "batch", self.note("The kettle is new."))

    def test_a_key_open_to_others_only_needs_its_permissions(self):
        key = self.withdraw_a_note()
        key.chmod(0o644)
        text = self.reason("batch", self.note("The kettle is new."))
        self.assertIn("WITHDRAWAL_KEY_UNREADABLE", text)
        self.assertIn("chmod 600", text)
        self.assertIn("set it aside", text)
        key.chmod(0o600)
        ct.invoke(self.cfg, "batch", self.note("The kettle is new."))

    def use_wal(self):
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(con.execute("PRAGMA journal_mode=wal").fetchone()[0], "wal")

    def test_a_writer_of_a_wal_database_is_seen_as_busy(self):
        self.use_wal()
        self.hold("IMMEDIATE")
        self.assert_busy(said("UNAVAILABLE", cfg=self.cfg))

    def test_looking_at_a_wal_database_does_not_checkpoint_it(self):
        self.use_wal()
        subprocess.run([sys.executable, "-I", "-c", DIE, str(self.db)], check=True)
        wal = Path(f"{self.db}-wal")
        before = self.db.read_bytes(), wal.read_bytes()
        self.assertTrue(before[1])
        self.assertIn("not known", said("UNAVAILABLE", cfg=self.cfg))
        self.assertEqual(before, (self.db.read_bytes(), wal.read_bytes()))


class Advice(unittest.TestCase):
    def test_the_detail_decides(self):
        for detail, words in (
            ("DATABASE_BUSY", "Repeat"),
            ("DATABASE_DAMAGED", "is lost"),
            ("DATABASE_MISSING", "Put it back"),
            ("DATABASE_NEWER", "newer Cortex"),
            ("RESTORE_IN_PROGRESS", "Repeat"),
            ("WITHDRAWAL_KEY_MISSING", "Put withdrawal.key back"),
        ):
            with self.subTest(detail):
                text = said("UNAVAILABLE", f"{detail}: something Cortex explains")
                self.assertIn(detail, text)
                self.assertIn(words, text)
                self.assertNotIn("something Cortex explains", text)
                self.assertIn(words, said("UNAVAILABLE", detail))

    def test_a_missing_key_or_ledger_never_advises_restore(self):
        for detail in (
            "WITHDRAWAL_KEY_MISSING",
            "WITHDRAWAL_KEY_UNREADABLE",
            "WITHDRAWAL_KEY_CHANGED",
            "WITHDRAWAL_LEDGER_MISSING",
            "WITHDRAWAL_LEDGER_UNREADABLE",
            "WITHDRAWAL_LEDGER_STALE",
        ):
            with self.subTest(detail):
                text = said("UNAVAILABLE", detail)
                self.assertIn("back", text)
                self.assertNotIn("restore", text)

    def test_whoever_names_restore_says_what_is_lost(self):
        texts = [said("UNAVAILABLE", reason) for reason in ct.ADVICE]
        named = [t for t in texts if "memory restore" in t]
        self.assertTrue(named)
        for text in named:
            self.assertIn("is lost", text)

    def test_an_unknown_cause_is_said_and_restore_is_not_advised(self):
        for code in ("UNAVAILABLE", "ERR_SQLITE_ERROR"):
            text = said(code)
            self.assertIn("not known", text)
            self.assertNotIn("restore", text)

    def test_a_strange_detail_is_neither_shown_nor_fatal(self):
        for detail in (
            "SOMETHING_NEW: /secret/path",
            "DATABASE_DAMAGED_NOT: x",
            "free text \x1b[31m DATABASE_DAMAGED",
            "A" * 5000,
            "",
            7,
            ["DATABASE_DAMAGED"],
            {"code": "DATABASE_DAMAGED"},
        ):
            with self.subTest(repr(detail)[:40]):
                text = said("UNAVAILABLE", detail)
                self.assertTrue(text.startswith("Cortex · UNAVAILABLE. "))
                self.assertIn("not known", text)
                self.assertNotIn("restore", text)
        self.assertEqual(said("some rare\ntext"), said("UNAVAILABLE"))

    def test_final_codes_stay_final(self):
        for code in ct.FINAL:
            with self.subTest(code):
                self.assertRaises(Refused, ct.fail, code, "DATABASE_BUSY")
                self.assertRaises(Refused, ct.fail, code)
        with self.assertRaises(Stop) as caught:
            ct.fail("UNAVAILABLE", "DATABASE_BUSY")
        self.assertNotIsInstance(caught.exception, Refused)

    def test_the_detail_of_the_command_line_reaches_the_advice(self):
        line = b'{"error":"UNAVAILABLE","detail":"DATABASE_NEWER: made up"}\n'
        done = subprocess.CompletedProcess([], 1, b"", line)
        cfg = ct.synthetic(Path("/nonexistent"), str(ct.ENGINE))
        with patch("s2.transport.node", return_value=["node"]):
            with patch("subprocess.run", return_value=done):
                with self.assertRaisesRegex(Stop, "DATABASE_NEWER.*newer Cortex"):
                    ct.invoke(cfg, "status", {})

    def test_an_error_through_mcp_keeps_its_detail(self):
        for value in (
            "UNAVAILABLE: DATABASE_BUSY",
            '{"error":"UNAVAILABLE","detail":"DATABASE_BUSY: made up"}',
            {"error": "UNAVAILABLE", "detail": "DATABASE_BUSY"},
        ):
            with self.subTest(value=value):
                with patch("s2.transport.server") as opening:
                    opening.return_value.__enter__.return_value.call.return_value = (False, value)
                    cfg = ct.synthetic(Path("/nonexistent"), str(ct.ENGINE))
                    with self.assertRaisesRegex(Stop, "DATABASE_BUSY.*Repeat"):
                        ct.through_mcp(cfg, "search", {})


if __name__ == "__main__":
    unittest.main()
