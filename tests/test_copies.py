"""Copies that recover the memory without bringing back what was withdrawn."""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import test_savia
from test_savia import must, saved

from s2 import brains, contracts, copies, start
from s2 import memory as mem
from s2 import transport as ct
from s2.base import ROOT, Stop, home, sha


def withdrawn(ident, version=1):
    return must(mem.change([], ident, version, "No longer true"))


def full(real=ct.invoke):
    """Cortex over its export limit, without writing thousands of notes."""

    def invoke(cfg, op, args):
        if op == "export":
            raise Stop("Cortex · LIMIT_EXCEEDED")
        return real(cfg, op, args)

    return patch("s2.transport.invoke", side_effect=invoke)


def held(folder):
    """What Cortex answers for every note of a base: the digest of its text, or None if withdrawn."""
    cfg = ct.synthetic(folder, str(ct.ENGINE))
    with closing(sqlite3.connect(Path(folder, "cortex.sqlite"))) as con:
        ids = [row[0] for row in con.execute("SELECT id FROM records")]
    out = {}
    for i in range(0, len(ids), 100):
        for row in ct.records(cfg, ids[i : i + 100])[0]:
            out[row["record_id"]] = row["text"] and sha(row["text"].encode())
    return out


def texts(folder):
    """The same, read straight from the file, for the many cases of a cut."""
    with closing(sqlite3.connect(Path(folder, "cortex.sqlite"))) as con:
        rows = con.execute("SELECT id, text FROM records").fetchall()
    return {i: text and sha(text.encode()) for i, text in rows}


def faults(expected, found):
    """How a recovered base differs from the list taken before losing it."""
    out = set()
    for ident, digest in expected.items():
        if ident not in found:
            out.add("missing")
        elif digest is None and found[ident]:
            out.add("came back")
        elif found[ident] != digest:
            out.add("changed")
    return out | ({"unexpected"} if set(found) - set(expected) else set())


def line(ident, **more):
    """A line of the withdrawal ledger. A correction adds `superseded_by`; a withdrawal, its mark."""
    row = {"namespace": "personal", "id": ident, **more}
    return json.dumps(row, separators=(",", ":")) + "\n"


class Ledgers(unittest.TestCase):
    def test_a_corrected_note_counts_for_the_mark_and_is_not_withdrawn(self):
        text = line("a", superseded_by="b") + line("c", mark="1") + line("d")
        ledger = copies.Ledger(text, "personal")
        self.assertEqual(ledger.ids, ["a", "c", "d"])
        self.assertEqual(ledger.mark, copies.marks(["a", "c", "d"])[-1])
        self.assertEqual(ledger.withdrawn, {"c", "d"})
        # It was corrected first and withdrawn later.
        self.assertIn("a", copies.Ledger(text + line("a"), "personal").withdrawn)
        # In doubt it counts as withdrawn, which hides more.
        self.assertEqual(copies.Ledger(line("a", superseded_by=None), "personal").withdrawn, {"a"})

    def test_of_all_that_is_said_of_a_note_what_says_most_stays(self):
        corrected, gone = line("a", superseded_by="b"), line("a")
        marked, joined = line("a", mark="1"), line("a", mark="2", mark_namespace="other")
        for said, left in (
            ([corrected, gone], gone),
            ([gone, corrected], gone),
            ([corrected, gone, marked], marked),
            ([marked, corrected], marked),
            # Another base was joined to this one: its mark also recognises the text.
            ([marked, joined, marked], marked + joined),
            ([marked, line("a", mark="3")], marked),
            ([corrected + line("c"), line("d") + gone], gone + line("c") + line("d")),
        ):
            with self.subTest(said):
                ledgers = [copies.Ledger(text, "personal") for text in said]
                self.assertEqual(copies.merged(ledgers), left)


@unittest.skipUnless(shutil.which("node"), "Cortex needs Node.js")
class Copies(test_savia.Fresh):
    def setUp(self):
        super().setUp()
        brains.put("main", {"kind": "own"}, True)
        self.cortex = home() / "cortex"

    def save(self, text):
        return saved([{"text": text, "source": "test"}])["observe"][0]["record_id"]

    def snapshot(self):
        shutil.copytree(self.cortex, self.root / "earlier")

    def go_back(self):
        """Base, ledger and mirror return to the snapshot, with the dates they had."""
        shutil.rmtree(self.cortex)
        shutil.copytree(self.root / "earlier", self.cortex)

    def backups(self):
        return {p.name: p.read_bytes() for p in (home() / "backups").rglob("*") if p.is_file()}

    def base(self):
        """Every byte of the memory: base, ledger, mirror and key."""
        return {
            str(p.relative_to(self.cortex)): p.read_bytes()
            for p in self.cortex.rglob("*")
            if p.is_file()
        }

    def former(self):
        """A copy as Savia2 0.6 left it: the bare export of Cortex."""
        data = ct.invoke(ct.configuration(), "export", {})[0]
        folder = home() / "backups" / ct.space(ct.configuration())
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "manual-2026-12-01T100000-abc123.json"
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n")
        return path

    def rewrite(self, path, **parts):
        """The same copy with some of its parts changed."""
        with zipfile.ZipFile(path) as z:
            held = {n: z.read(n) for n in z.namelist()}
        with zipfile.ZipFile(path, "w") as z:
            for name, blob in held.items():
                change = parts.get(name.split(".")[0])
                new = change(blob) if change else blob
                self.assertEqual(new != blob, bool(change))
                z.writestr(name, new)

    # What a copy holds.

    def test_a_copy_holds_the_export_the_ledger_and_its_mark(self):
        self.save("Stays")
        self.assertNotIn("key", mem.backup())
        withdrawn(self.save("Goes"))
        out = mem.backup()
        with zipfile.ZipFile(out["file"]) as z:
            self.assertEqual(sorted(z.namelist()), ["copy.json", "export.json", "withdrawn.jsonl"])
            about, export = (json.loads(z.read(n)) for n in ("copy.json", "export.json"))
            ledger = z.read("withdrawn.jsonl")
            blob = b"".join(z.read(n) for n in z.namelist())
        self.assertEqual(ledger, (self.cortex / "cortex.sqlite.withdrawn").read_bytes())
        self.assertEqual({about["watermark"], export["watermark"]}, {out["watermark"]})
        key = self.cortex / "state/withdrawal.key"
        self.assertNotIn(key.read_text().strip().encode(), blob)
        self.assertEqual((out["key"]["file"], out["key"]["found"]), (str(key), True))
        self.assertIn("apart", out["key"]["why"])

    def test_a_copy_whose_parts_do_not_match_is_not_a_copy(self):
        self.save("Stays")
        withdrawn(self.save("Goes"))
        good = Path(mem.backup()["file"])
        whole, before = good.read_bytes(), self.base()
        changes = {
            "ledger emptied": {"withdrawn": lambda b: b""},
            "another record": {"withdrawn": lambda b: re.sub(rb'"id":"..', b'"id":"zz', b)},
            "another mark": {"copy": lambda b: b.replace(b'"watermark": "1:', b'"watermark": "2:')},
            "another text": {"export": lambda b: b.replace(b"Stays", b"Lies!")},
        }
        for what, parts in changes.items():
            with self.subTest(what):
                good.write_bytes(whole)
                self.rewrite(good, **parts)
                self.assertNotEqual(good.read_bytes(), whole)
                self.assertRaises(Stop, mem.restore, good.name)
                self.assertRaises(Stop, mem.restore)
                self.assertEqual(self.base(), before)
        good.write_bytes(whole[: len(whole) // 2])
        self.assertRaises(Stop, mem.restore)
        # An older good one is used, and the answer names the one passed over.
        good.write_bytes(whole)
        newer = Path(mem.backup()["file"])
        self.rewrite(newer, withdrawn=lambda b: b"")
        out = mem.restore()
        self.assertEqual((out["restored_from"], out["passed_over"]), (good.name, [newer.name]))

    def test_copies_made_before_are_still_recovered(self):
        stays, goes = self.save("Stays"), self.save("Goes")
        bare = self.former()
        withdrawn(goes)
        mem.restore(bare.name)
        self.assertEqual(held(self.cortex), {stays: sha(b"[shared] Stays"), goes: None})
        raw = bare.with_name("manual-2026-12-02T100000-abc123.sqlite")
        shutil.copyfile(self.cortex / "cortex.sqlite", raw)
        withdrawn(stays)
        mem.restore(raw.name)
        self.assertEqual(held(self.cortex), {stays: None, goes: None})

    # Which withdrawals must be known before recovering.

    def test_a_ledger_that_went_back_stops_the_recovery(self):
        withdrawn(self.save("Long ago"))
        stays, goes = self.save("Stays"), self.save("Goes")
        copy = Path(mem.backup()["file"]).name
        self.snapshot()
        withdrawn(goes)
        self.go_back()
        before = self.base()
        with self.assertRaises(Stop) as stop:
            mem.restore()
        said = str(stop.exception)
        self.assertIn(goes, said)
        self.assertNotIn(stays, said)
        self.assertNotIn("Goes", said)
        self.assertIn("cortex.sqlite.withdrawn", said)
        self.assertEqual(self.base(), before)
        # Going on names exactly what may come back.
        for answer in ("", "all", stays, f"{goes},{stays}"):
            self.assertRaises(Stop, mem.restore, f"{copy}:returning={answer}")
        self.assertEqual(self.base(), before)
        option = re.search(r"memory restore (\S+:returning=\S+)", said).group(1)
        self.assertEqual(self.cli("memory", "restore", option)["returned"], [goes])
        now = held(self.cortex)
        self.assertEqual((now[stays], now[goes]), (sha(b"[shared] Stays"), sha(b"[shared] Goes")))
        # It was decided: it is not asked again, and the note can be withdrawn again.
        self.assertEqual(mem.daily_copies(), {})
        withdrawn(goes)
        mem.restore(copy)
        self.assertIsNone(held(self.cortex)[goes])

    def test_a_withdrawal_that_cannot_be_named_also_stops_it(self):
        withdrawn(self.save("Long ago"))
        first, second = self.save("First"), self.save("Second")
        mem.backup()
        self.snapshot()
        # Withdrawn by another program: only the mark of the next receipt counts it.
        entry = {"record_id": first, "expected_version": 1, "reason": "x", "idempotency_key": "k"}
        body = {"schema_version": 1, "observe": [], "retire": [entry]}
        ct.invoke(ct.configuration(), "batch", body)
        withdrawn(second)
        self.go_back()
        with self.assertRaisesRegex(Stop, f"returning={second},unnamed"):
            mem.restore()

    def test_the_ledger_of_a_copy_replaces_one_that_went_back(self):
        withdrawn(self.save("Long ago"))
        stays, goes = self.save("Stays"), self.save("Goes")
        old = Path(mem.backup()["file"]).name
        self.snapshot()
        withdrawn(goes)
        mem.backup()
        for source in (old, None):
            self.go_back()
            self.assertTrue(held(self.cortex)[goes])
            mem.restore(source)
            now = held(self.cortex)
            self.assertEqual((now[stays], now[goes]), (sha(b"[shared] Stays"), None))

    def test_without_the_key_it_stops_and_says_so(self):
        self.save("Stays")
        withdrawn(self.save("Goes"))
        mem.backup()
        key = self.cortex / "state/withdrawal.key"
        apart = self.root / "withdrawal.key"
        key.rename(apart)
        before = self.base()
        with self.assertRaisesRegex(Stop, "withdrawal.key"):
            mem.restore()
        self.assertEqual(self.base(), before)
        self.assertEqual(list(self.cortex.glob("damaged-*")), [])
        shutil.copy(apart, key)
        mem.restore()

    # The daily copy.

    def test_a_folder_that_went_back_makes_no_daily_copy_and_deletes_none(self):
        withdrawn(self.save("Long ago"))
        goes = self.save("Goes")
        self.snapshot()
        withdrawn(goes)
        for day in range(1, 8):
            with patch("s2.copies.utc", return_value=f"2026-01-{day:02}T10:00:00+00:00"):
                copies.bundle(ct.configuration(), "daily")
        before = self.backups()
        self.assertEqual(len(before), 7)
        self.go_back()
        # Receipts are not needed to see it.
        shutil.rmtree(home() / "receipts")
        for change in (lambda: None, lambda: self.save("Written on top")):
            change()
            failed = start.start()["backup_failed"]["main"]
            self.assertIn("withdraw", failed)
            self.assertIn("memory restore", failed)
            self.assertEqual(self.backups(), before)
        mem.restore()
        self.assertIsNone(held(self.cortex)[goes])
        self.assertEqual(mem.daily_copies(), {})

    def test_what_a_cut_left_half_done_is_deleted_later(self):
        self.save("Stays")
        now, before = self.cortex / ".part-now", self.cortex / ".part-before"
        for folder in (now, before):
            folder.mkdir()
            (folder / "cortex.sqlite").write_text("half")
        os.utime(before, (0, 0))
        mem.daily_copies()
        self.assertEqual((now.exists(), before.exists()), (True, False))

    # The whole rehearsal.

    def rehearse(self, expected):
        """Copy, lose the base, recover, and compare with the list. Then, three impostors."""
        made = mem.backup()
        for p in self.cortex.glob("cortex.sqlite*"):
            p.unlink()
        shutil.rmtree(self.cortex / "state/withdrawn")
        self.assertRaises(Stop, ct.configuration)
        out = mem.restore()
        self.assertEqual(out["restored_from"], Path(made["file"]).name)
        self.assertEqual(faults(expected, held(self.cortex)), set())
        gone = next(i for i, digest in expected.items() if digest is None)
        kept = next(i for i, digest in expected.items() if digest)
        text = "UPDATE records SET text='x', version=1, withdrawn_at=NULL WHERE id=?"
        for fault, sql, args in (
            ("missing", "DELETE FROM records", ()),
            ("changed", "UPDATE records SET text='x' WHERE id=?", (kept,)),
            ("came back", text, (gone,)),
        ):
            with self.subTest(fault):
                impostor = self.root / fault
                impostor.mkdir()
                for name in ("scope.json", "cortex.sqlite"):
                    shutil.copy(self.cortex / name, impostor)
                with closing(sqlite3.connect(impostor / "cortex.sqlite")) as con, con:
                    con.execute(sql, args)
                self.assertEqual(faults(expected, held(impostor)), {fault})
        return made

    def test_rehearsal(self):
        expected = {}
        for i in range(6):
            expected[self.save(f"Note {i}")] = sha(f"[shared] Note {i}".encode())
        for ident in list(expected)[:2]:
            withdrawn(ident)
            expected[ident] = None
        self.rehearse(expected)

    def test_rehearsal_over_the_export_limit(self):
        expected = {}
        cfg = ct.init(ct.configuration()) and ct.configuration()
        # Cortex exports up to 8 MiB.
        for first in range(0, 140, 70):
            rows = [
                {
                    "text": f"Note {i} " + "x" * 65000,
                    "source_ref": "test",
                    "observed_at": "2026-01-01T00:00:00.000Z",
                    "idempotency_key": f"k{i}",
                }
                for i in range(first, first + 70)
            ]
            body = {"schema_version": 1, "observe": rows, "retire": []}
            for row, got in zip(rows, ct.invoke(cfg, "batch", body)[0]["observe"]):
                expected[got["record_id"]] = sha(row["text"].encode())
        withdrawn(next(iter(expected)))
        expected[next(iter(expected))] = None
        made = self.rehearse(expected)
        self.assertIn("OVER_BACKUP_LIMIT", made["warnings"])
        # Withdrawn after the copy: its text is erased from the file that comes back, not only hidden.
        late = list(expected)[1]
        withdrawn(late)
        mem.restore()
        with closing(sqlite3.connect(self.cortex / "cortex.sqlite")) as con:
            row = con.execute("SELECT text, version FROM records WHERE id=?", (late,)).fetchone()
        self.assertEqual(row, (None, 2))

    def test_what_was_corrected_after_the_copy_is_hidden_and_not_erased(self):
        corrected, gone = self.save("Before"), self.save("Secret")
        with full():
            mem.backup()
        with Path(ct.paths(ct.configuration())[1] + ".withdrawn").open("a") as ledger:
            ledger.write(line(corrected, superseded_by="another") + line(gone))
        mem.restore()
        self.assertEqual(held(self.cortex), {corrected: None, gone: None})
        self.assertEqual(texts(self.cortex), {corrected: sha(b"[shared] Before"), gone: None})

    # A cut at any step.

    def cuts(self, act, check):
        """Run `act` in a child that dies just before each change it makes to the disk, in turn."""
        kept = self.root / "kept"
        shutil.copytree(home(), kept)
        step = 0
        while True:
            step += 1
            shutil.rmtree(home())
            shutil.copytree(kept, home())
            pid = os.fork()
            if not pid:
                code = 3
                try:
                    left = [step]

                    def die(event, args):
                        writes = event == "open" and (args[2] or 0) & (os.O_WRONLY | os.O_RDWR)
                        if writes or event in CHANGES:
                            left[0] -= 1
                            if not left[0]:
                                os._exit(9)

                    sys.addaudithook(die)
                    act()
                    code = 0
                finally:
                    os._exit(code)
            code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
            self.assertIn(code, (0, 9), f"step {step}")
            with self.subTest(step=step):
                check(code == 0)
            if code == 0:
                shutil.rmtree(home())
                kept.rename(home())
                return step

    def strangers(self):
        """Files or folders of the profile that others could open."""
        return [str(p) for p in [home(), *home().rglob("*")] if p.lstat().st_mode & 0o077]

    def test_a_cut_while_copying(self):
        self.save("Stays")
        withdrawn(self.save("Goes"))
        for day in range(1, 8):
            with patch("s2.copies.utc", return_value=f"2026-01-{day:02}T10:00:00+00:00"):
                copies.bundle(ct.configuration(), "daily")
        self.save("Later")
        cfg, base = ct.configuration(), self.base()
        for limit in (False, True):
            real = ct.invoke(cfg, "export", {})
            answer = {"side_effect": Stop("LIMIT_EXCEEDED")} if limit else {"return_value": real}

            def check(ended):
                self.assertEqual(self.base(), base)
                daily = sorted((home() / "backups").rglob("daily-*"))
                self.assertLessEqual(len(daily), 7)
                self.assertGreaterEqual(len(daily), 6)
                for p in daily:
                    copies.sealed(p)
                if ended:
                    self.assertGreater(daily[-1].name, "daily-2026-02")
                self.assertEqual(self.strangers(), [])

            with self.subTest(limit=limit), patch("s2.transport.invoke", **answer):
                os.umask(0o022)
                self.assertGreater(
                    self.cuts(lambda: self.assertEqual(mem.daily_copies(), {}), check), 5
                )

    def test_a_cut_while_recovering(self):
        first, goes = self.save("Stays"), self.save("Goes")
        built = self.root / "built.sqlite"

        def restored(cfg, bundle, mark):
            shutil.copyfile(built, Path(cfg["dir"], "cortex.sqlite"))

        for limit in (False, True):
            if limit:
                with full():
                    copy = Path(mem.backup()["file"]).name
            else:
                copy = Path(mem.backup()["file"]).name
            if not limit:
                withdrawn(goes)
                # What Cortex builds from this copy, made once: the cuts are in the steps around it.
                mem.restore(copy)
                shutil.copyfile(self.cortex / "cortex.sqlite", built)
            last = self.save(f"After the copy {limit}")
            after = {i: d for i, d in held(self.cortex).items() if i != last}
            whole = self.base()["cortex.sqlite"]

            def check(ended):
                now = (self.cortex / "cortex.sqlite").read_bytes()
                if ended or now != whole:
                    self.assertEqual(texts(self.cortex), after)
                else:
                    ledger = (self.cortex / "cortex.sqlite.withdrawn").read_text()
                    self.assertIn(goes, ledger)
                    self.assertFalse(list(self.cortex.glob("cortex.sqlite-*")))
                self.assertEqual(self.strangers(), [])

            with (
                self.subTest(limit=limit),
                patch("s2.transport.restore", restored),
                patch("s2.transport.status", return_value={}),
            ):
                os.umask(0o022)
                self.assertGreater(self.cuts(lambda: mem.restore(copy), check), 8)
        self.assertIn(first, after)

    # What was saved after the copy, when the recovery does not end.

    def receipts(self):
        return {p.name: p.read_bytes() for p in (home() / "receipts").rglob("op-*") if p.is_file()}

    def test_a_recovery_that_stops_as_busy_leaves_the_receipts(self):
        self.save("Stays")
        mem.backup()
        later = self.save("Later")
        before = self.receipts()
        with closing(sqlite3.connect(self.cortex / "cortex.sqlite")) as con:
            con.execute("BEGIN EXCLUSIVE")
            with self.assertRaisesRegex(Stop, "Nothing was changed.*busy"):
                mem.restore()
        self.assertEqual(self.receipts(), before)
        # The same request still gets the note that is there.
        self.assertEqual(self.save("Later"), later)
        self.assertEqual(mem.restore()["operations_after_the_copy"], 1)
        # That recovery ended and was told: the next one does not count it again.
        self.assertEqual(mem.restore()["operations_after_the_copy"], 0)
        again = self.save("Later")
        self.assertTrue(held(self.cortex)[again])

    def test_after_a_cut_the_next_recovery_still_counts_what_is_lost(self):
        self.save("Stays")
        copy = Path(mem.backup()["file"]).name
        built = self.root / "built.sqlite"
        shutil.copyfile(self.cortex / "cortex.sqlite", built)
        self.save("Later")
        self.save("Later still")
        before, whole = self.receipts(), self.base()["cortex.sqlite"]

        def restored(cfg, bundle, mark):
            shutil.copyfile(built, Path(cfg["dir"], "cortex.sqlite"))

        seen = set()

        def check(ended):
            if ended:
                return
            changed = (self.cortex / "cortex.sqlite").read_bytes() != whole
            seen.add(changed)
            # The next session puts the receipts back if the base is still the one they speak of.
            mem.daily_copies()
            here = {n for n in self.receipts() if n.endswith(".json")}
            self.assertEqual(len(here), 1 if changed else len(before))
            if not changed:
                self.assertEqual(self.receipts(), before)
            lost = mem.restore(copy)["operations_after_the_copy"]
            self.assertEqual(lost, 2)

        with (
            patch("s2.transport.restore", restored),
            patch("s2.transport.status", return_value={}),
        ):
            self.cuts(lambda: mem.restore(copy), check)
        self.assertEqual(seen, {False, True})

    # What the copies need from Cortex.

    def test_an_edition_that_the_copies_cannot_follow_is_not_adopted(self):
        changes = {
            "mark": ("store.ts", "ids.map(id => id + '\\n')", "ids.map(id => id + ';')"),
            "mirror": ("store.ts", "'withdrawn', key + '.jsonl'", "'gone', key + '.jsonl'"),
            "lock": ("restore_lock.ts", "'.restore-lock'", "'.other-lock'"),
            "recover": ("store.ts", "process.env.CORTEX_WITHDRAWAL_WATERMARK", "process.env.OTHER"),
        }
        for what, (name, old, new) in changes.items():
            with self.subTest(what):
                repo = self.root / what
                shutil.copytree(ct.ENGINE, repo)
                file = repo / "src" / name
                self.assertIn(old, file.read_text())
                file.write_text(file.read_text().replace(old, new))
                with self.assertRaisesRegex(Stop, what):
                    contracts.cortex(repo)
        with patch("s2.copies.notes", return_value={}), self.assertRaisesRegex(Stop, "database"):
            contracts.cortex(ct.ENGINE)

    def test_an_edition_whose_copies_lose_what_a_note_said_is_not_adopted(self):
        """The built-in engine cannot correct a note, so here it says that it did."""
        real = ct.invoke

        def corrects(cfg, op, args):
            if op == "batch" and args["observe"] and "replaces" in args["observe"][0]:
                (new,) = args["observe"]
                (old,) = new.pop("replaces")
                args = contracts.batch([new["text"]], [(old["record_id"], 1)])
            return real(cfg, op, args)

        with patch("s2.transport.invoke", side_effect=corrects):
            with self.assertRaisesRegex(Stop, "loses what a note said"):
                contracts.cortex(ct.ENGINE)

    def test_an_answer_counts_by_what_it_holds_and_not_by_its_version(self):
        said = {"schema_version": "3", "status": "ok", "data": {"hits": []}, "warnings": []}
        cfg = {"kind": "own", "mcp": True}
        with patch("s2.transport.server") as server:
            call = server.return_value.__enter__.return_value.call
            call.return_value = (True, said)
            self.assertEqual(ct.invoke(cfg, "search", {}), ({"hits": []}, []))
            for wrong in ({**said, "status": "partial"}, {**said, "data": None}, {}):
                call.return_value = (True, wrong)
                with self.subTest(wrong), self.assertRaisesRegex(Stop, "Incompatible"):
                    ct.invoke(cfg, "search", {})

    def test_the_help_says_how_to_go_on(self):
        with patch.dict(os.environ, COLUMNS="200"):
            said = subprocess.run(
                [str(ROOT / "savia"), "memory", "restore", "--help"],
                capture_output=True,
                text=True,
                timeout=test_savia.HANG,
            ).stdout
        self.assertIn("COPY:returning=ID,ID", said)


CHANGES = ("os.rename", "os.remove", "os.link", "os.mkdir", "os.rmdir", "os.chmod")

if __name__ == "__main__":
    unittest.main()
