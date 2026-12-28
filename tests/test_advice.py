"""What Savia2 advises when the memory fails. Advice must never cost data by mistake."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from test_savia import Fresh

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
        mem.remember([{"text": "The kettle is red.", "source": "test"}])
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
