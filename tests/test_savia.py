"""Reproducible tests without a provider, an account or a network."""

import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from s2 import brains, consent, proposals, start
from s2 import catalog as cat
from s2 import jobs as j
from s2 import memory as mem
from s2 import transport as ct
from s2.base import ROOT, Stop, encode, home, parse, save
from tools.compare import compare
from tools.pulse import pulse

# Seconds. A guard against a command that hangs, not a measure of speed:
# on a busy machine a test goes slowly and still passes.
HANG = 600


def yes(done):
    """The person approves what was just proposed. What the memory answered, all together."""
    rows = proposals.approve([(r["id"], r["digest"]) for r in done["proposals"]])["approved"]
    out = {k: v for r in rows for k, v in r.items()}
    out.update({k: [x for r in rows for x in r.get(k, [])] for k in ("observe", "retire")})
    return {**out, "verified": all(r["verified"] for r in rows)}


def must(done):
    """The same, for what has to be saved now."""
    out = yes(done)
    if not out["verified"]:
        raise Stop(out["reason"])
    return out


def saved(notes):
    return must(mem.remember(notes))


class Fresh(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="savia2 test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            {
                "SAVIA2_HOME": str(self.root / "state"),
                "CORTEX_STATE_DIR": "",
                "SAVIA2_PROJECT": "",
                # The tests may run inside Claude Code. Those about its hook say so.
                "CLAUDECODE": "",
                "HOME": str(self.root),
            },
        )
        env.start()
        self.addCleanup(env.stop)
        prev = os.umask(0o077)
        self.addCleanup(os.umask, prev)
        self.dest = self.root / "delivery.md"
        self.dest.write_text("Proof on L1.")

    def task(self, **kwargs):
        return j.create(
            "meeting-agreements", "Summarise the minutes", ["Date", "Origin"], **kwargs
        )["id"]

    def cli(self, *args, raw=b"", rc=0):
        proc = subprocess.run(
            [str(ROOT / "savia"), *args], capture_output=True, timeout=HANG, input=raw
        )
        self.assertEqual(proc.returncode, rc, proc.stderr[:200])
        return parse(proc.stdout if proc.stdout else proc.stderr)


class Basics(Fresh):
    def test_start_without_data(self):
        info = self.cli("start")
        self.assertEqual(len(cat.browse()), 6)
        self.assertEqual(info["setup"]["next"]["step"], "memory")
        self.assertEqual(mem.search("workshop")["state"], "new")
        self.assertFalse(home().exists())
        self.assertLess(len(encode(info)), 1200)

    def test_claude_project(self):
        self.assertLess((ROOT / "CLAUDE.md").stat().st_size, 3000)
        self.assertTrue((ROOT / ".claude/skills/savia2/SKILL.md").is_file())
        self.assertEqual(len(list((ROOT / ".claude/agents").glob("*.md"))), 2)
        hooks = parse((ROOT / ".claude/settings.json").read_bytes())["hooks"]
        self.assertEqual(list(hooks), ["SessionStart", "PostToolUse", "PreToolUse"])

    def test_never_writes_in_the_project(self):
        with patch.dict(os.environ, {"SAVIA2_HOME": str(ROOT / "data")}):
            self.assertRaises(Stop, home)

    def test_state_from_01_is_not_mixed(self):
        (self.root / "state").mkdir()
        save(home() / "catalog.json", {"local": {}, "retiradas": {}, "historial": []})
        self.assertRaises(Stop, cat.registry)
        (home() / "recibos").mkdir()
        self.assertRaises(Stop, home)

    def test_permissions_and_links(self):
        d = home()
        d.mkdir()
        d.chmod(0o755)
        self.assertRaises(Stop, home)
        d.chmod(0o700)
        (d / "tasks").symlink_to(self.root)
        self.assertRaises(Stop, self.task)

    def test_ambiguous_fields(self):
        for raw in ('{"one":1,"one":1}', '{"n":NaN}'):
            self.assertRaises(Stop, parse, raw)

    def test_compute_and_error(self):
        raw = (ROOT / "examples/view.json").read_bytes()
        self.assertEqual(self.cli("compute", raw=raw)["result"]["facts"][0]["object"], "basic")
        self.cli("compute", raw=b'{"as_of":"no"}', rc=2)

    def test_search_present_and_absent(self):
        self.assertEqual(cat.browse("Méeting minutes")[0]["id"], "meeting-agreements")
        self.assertEqual(cat.browse("zqxx!!"), [])
        self.assertRaises(Stop, cat.live, "unknown")

    def test_catalogue_recomputed(self):
        for key, pin in cat.index().items():
            self.assertEqual(cat.compact(cat.live(key)), pin)

    def test_integrity_and_retirement(self):
        name = "meeting-agreements"
        with patch.object(cat, "BUILTIN", self.root / "catalog"):
            shutil.copytree(ROOT / "catalog", cat.BUILTIN)
            (cat.BUILTIN / name / "SKILL.md").write_text("another guide")
            self.assertRaises(Stop, cat.live, name)
        item = cat.edit("retire", name, reason="Expired")
        self.assertRaises(Stop, cat.live, name)
        self.assertRaises(Stop, cat.edit, "restore", name, "0" * 64, "reviewed")
        cat.edit("restore", name, item["digest"], "reviewed")
        self.assertEqual(cat.live(name)["digest"], item["digest"])

    def test_import_and_update_data_only(self):
        source = cat.BUILTIN / "meeting-agreements"
        pkg = self.root / "sample"
        pkg.mkdir()
        for key in ["SKILL.md", "capability.json"]:
            (pkg / key).write_text(
                (source / key).read_text().replace("meeting-agreements", "sample")
            )
        (pkg / "script.sh").write_text("exit 99")
        pin = cat.content(pkg)["digest"]
        self.assertRaises(Stop, cat.edit, "install", pkg, "0" * 64)
        cat.edit("install", pkg, pin)
        self.assertRaises(Stop, cat.edit, "install", pkg, pin)
        self.assertNotIn("program", cat.live("sample"))
        f = pkg / "capability.json"
        m = parse(f.read_bytes())
        m["version"] = "0.3.0"
        f.write_bytes(encode(m))
        cat.edit("install", pkg, cat.content(pkg)["digest"])
        cat.export("sample", self.root / "outside")
        self.assertFalse((self.root / "outside/sample/script.sh").exists())
        m["effects"].append("publish")
        f.write_bytes(encode(m))
        self.assertRaises(Stop, cat.content, pkg)

    def test_grader_does_not_infer(self):
        good = parse((ROOT / "tests/decisions.json").read_bytes())["archive"]
        self.assertTrue(cat.grade("archive", good)["passed"])
        good["A"]["decision"] = "keep"
        self.assertEqual(
            self.cli("cap", "grade", "archive", raw=encode(good), rc=3)["failures"], ["A"]
        )

    def test_incomplete_measurement(self):
        data = parse((ROOT / "examples/pairs.json").read_bytes())
        report = compare(data)
        self.assertEqual(report["regressions"], 1)
        self.assertEqual(report["difference_B_minus_A"]["input_tokens"], 260)
        self.assertIsNone(report["difference_B_minus_A"]["usd"])
        self.assertRaises(Stop, compare, data[:-1])
        self.assertIn("?", pulse({}))
        self.assertIn("25%", pulse({"context_window": {"used_percentage": 25}}))


class Delegation(Fresh):
    def test_evidence_and_change(self):
        ident = self.task()
        first = j.delegate(ident)
        self.assertEqual(first, j.delegate(ident, again=True))
        self.assertRaises(Stop, j.delegate, ident)
        h = j.deliver(ident, self.dest)["sha256"]
        self.assertRaises(Stop, j.review, ident, h, "s2-executor", ["c1=L1", "c2=L2"])
        self.assertRaises(Stop, j.review, ident, h, "other", ["c1=L1"])
        self.assertRaises(Stop, j.review, ident, "0" * 64, "other", ["c1=L1", "c2=L2"])
        self.assertFalse(j.review(ident, h, "other", ["c1=L1", "c2=L2"])["authorises_publication"])
        self.dest.write_text("replaced content")
        self.assertFalse(j.show(ident)["valid"])

    def test_retry_with_a_reason(self):
        ident = self.task(budget=2)
        self.assertNotIn("method", j.delegate(ident, free=True)["package"])
        h = j.deliver(ident, self.dest)["sha256"]
        j.review(ident, h, "checker", ["c1=there is no date"], "Leaves the date out")
        self.assertRaises(Stop, j.delegate, ident)
        j.delegate(ident, change="Add the documented date and its origin")
        j.deliver(ident, self.dest)
        j.review(ident, h, "checker", ["c1=there is no date"], "Leaves the date out")
        self.assertRaises(Stop, j.delegate, ident, change="Try again")

    def test_expiry_and_cancellation(self):
        ident = self.task()
        job = j.load(ident)
        job["until"] = "2000-01-01T10:00:00+00:00"
        save(j.path(ident), job)
        self.assertRaises(Stop, j.delegate, ident)
        j.cancel(ident, "Obsolete")
        self.assertFalse(j.show(ident)["valid"])
        self.assertEqual(j.pending(), [])

    def test_changed_inputs(self):
        ident = self.task(inputs=[self.dest])
        self.dest.write_text("last-minute change")
        self.assertRaises(Stop, j.delegate, ident)

    def test_restoring_does_not_revalidate_a_mandate(self):
        ident = self.task()
        name = "meeting-agreements"
        row = cat.edit("retire", name, reason="change")
        cat.edit("restore", name, row["digest"], "still good")
        self.assertRaises(Stop, j.delegate, ident)

    def test_without_node(self):
        with patch("s2.transport.shutil.which", return_value=None):
            self.assertIsNone(start.probe())
            self.assertEqual(start.demo()["view"], "basic")
            self.assertRaises(Stop, saved, [{"text": "a", "source": "b"}])


@unittest.skipUnless(start.probe(), "Node.js 22.16+ with SQLite FTS5 is needed")
class Cortex(Fresh):
    note = [
        {
            "text": "The workshop was on Tuesday.",
            "source": "minutes:1",
            "date": "2026-12-10T09:00:00Z",
        }
    ]

    def saved(self, notes):
        brains.put("main", {"kind": "own"}, True)
        return saved(notes)

    def test_add_repeat_and_search(self):
        r = self.saved(self.note)
        key = r["observe"][0]["record_id"]
        self.assertEqual(self.saved(self.note)["observe"], r["observe"])
        self.assertEqual(mem.search("workshop")["references"][0]["record_id"], key)
        self.assertNotIn("Tuesday", str(mem.search("workshop", rank=True)))
        self.assertEqual(mem.view(key, len("[shared] The "), 8)["untrusted_text"], "workshop")
        self.assertNotIn(self.note[0]["text"], str(mem.history()))

    def test_replacement_and_dependencies(self):
        key = self.saved(self.note)["observe"][0]["record_id"]
        ident = self.task(refs=[key])
        self.assertEqual(j.impact(key)["revalidate"][0]["task"], ident)
        new = [{"text": "The workshop is on Friday.", "source": "minutes:2"}]
        self.assertRaises(Stop, mem.change, new, key, 4, "changed version")
        self.assertFalse(mem.search("friday")["references"])
        done = mem.change(new, key, 1, "Change")
        (asked,) = done["proposals"]
        # As it is delivered here, where no hook checks the yes.
        entry = consent.declared(proposals.find(asked["id"]))
        entry["approved"] = mem.fingerprint(entry)
        changed = must(done)
        self.assertTrue(changed["verified"])
        self.assertIn(ident, j.maintenance()["review"])
        self.assertEqual(mem.view(key)["state"], "withdrawn")
        self.assertFalse(j.show(ident)["valid"])
        self.assertRaises(Stop, j.delegate, ident)
        self.assertRaises(Stop, self.saved, self.note)
        self.assertEqual(mem.deliver(entry)["observe"], changed["observe"])

    def test_no_resurrection_or_partial_batch(self):
        key = self.saved(self.note)["observe"][0]["record_id"]
        must(mem.change([], key, 1, "Expiry"))
        again = {**self.note[0], "source": "minutes:3"}
        with self.assertRaisesRegex(Stop, "WITHDRAWN_BEFORE"):
            self.saved([{"text": "divisible trial", "source": "minutes:2"}, again])
        # One note, one yes: what was withdrawn does not drag the other down.
        self.assertEqual(len(mem.search("divisible")["references"]), 1)
        self.assertEqual(mem.search("tuesday")["references"], [])

    def exported(self, copy):
        with zipfile.ZipFile(copy) as z:
            return z.read("export.json")

    def test_batch_and_sealed_backup(self):
        self.cli("memory", "init")
        received = self.cli("memory", "batch", raw=(ROOT / "examples/batch.json").read_bytes())
        self.assertEqual(len(must(received)["observe"]), 2)
        meta = mem.backup()
        p = Path(meta["file"])
        self.assertEqual(meta["records"], 2)
        self.assertEqual(p.stat().st_mode & 0o777, 0o600)
        self.assertEqual(parse(self.exported(p))["sha256"], meta["seal"])
        self.assertEqual(home().stat().st_mode & 0o777, 0o700)

    def test_restore_old_backup_keeps_withdrawals(self):
        items = self.note + [{"text": "The stable agreement stands.", "source": "trial:b"}]
        key = self.saved(items)["observe"][0]["record_id"]
        old = mem.backup()
        must(mem.change([], key, 1, "No longer valid"))
        latest = mem.backup()
        cfg = ct.configuration()
        scope, db = ct.paths(cfg)
        # Restore into another synthetic database, with the current journal and mark.
        target = home() / "recovery.sqlite"
        shutil.copyfile(db + ".withdrawn", str(target) + ".withdrawn")
        env = ct.environment(cfg)
        env["CORTEX_WITHDRAWAL_WATERMARK"] = latest["watermark"]
        proc = subprocess.run(
            ct.node() + [str(ct.ENGINE / "src/cli.ts"), "restore", scope, str(target)],
            input=self.exported(old["file"]),
            env=env,
            capture_output=True,
            timeout=HANG,
        )
        self.assertEqual(proc.returncode, 0)
        ct.attach("main", "cortex", True, database=target, scope_file=scope, keys=cfg["keys"])
        self.assertFalse(mem.search("tuesday")["references"])
        self.assertEqual(len(mem.search("stable")["references"]), 1)

    def test_read_only_and_changed_scope(self):
        ct.init(ct.configuration())
        d = home() / "cortex"
        ct.attach("main", "cortex", True, True, directory=d)
        self.assertRaises(Stop, saved, self.note)
        self.assertRaises(Stop, mem.backup)
        save(d / "scope.json", {"principal": "other", "namespace": "personal"})
        self.assertRaises(Stop, ct.configuration)
        (home() / "memory.json").unlink()
        for old in ({}, {"local": False, "dir": str(d)}):
            save(home() / "cortex.json", old)
            self.assertRaises(Stop, ct.configuration)

    def test_expired_scope(self):
        ct.init(ct.configuration())
        d = home() / "cortex"
        q = home() / "expired.json"
        save(q, {"principal": "manager", "namespace": "test", "expires_at": "2000-01-01T00:00:00Z"})
        with self.assertRaisesRegex(Stop, "IDENTITY_EXPIRED"):
            ct.attach("main", "cortex", True, scope_file=q, database=d / "cortex.sqlite")
        self.assertTrue(ct.configuration()["local"])

    def test_never_replaces_a_lost_database(self):
        ct.init(ct.configuration())
        (home() / "cortex/cortex.sqlite").unlink()
        self.assertRaises(Stop, ct.configuration)

    def test_no_blind_retry(self):
        ct.init(ct.configuration())
        real = ct.invoke

        def uncertain(cfg, op, args):
            r = real(cfg, op, args)
            if op == "batch":
                raise subprocess.TimeoutExpired("batch", 0.1)
            return r

        brains.put("main", {"kind": "own"}, True)
        with patch("s2.transport.invoke", side_effect=uncertain):
            self.assertTrue(yes(mem.remember(self.note))["queued"])
        self.assertEqual(j.maintenance()["unconfirmed"], 1)
        self.assertEqual(mem.flush()["delivered"], 1)
        self.assertTrue(mem.history()[0]["receipt"]["observe"][0]["replayed"])
        self.assertEqual(len(mem.search("tuesday")["references"]), 1)

    def test_bad_input_does_not_leak_text(self):
        bad = dict(self.note[0], despite_withdrawal=True)
        out = self.cli("memory", "batch", raw=encode([bad]), rc=2)
        self.assertNotIn("tuesday", str(out))
        self.assertFalse(home().exists())

    def test_isolated_demo(self):
        self.assertFalse(start.demo()["real_data_used"])
        self.assertFalse(home().exists())

    def test_the_demo_ends_inside_claude_code_and_leaves_its_check_on(self):
        with patch.dict(os.environ, {"CLAUDECODE": "1"}):
            self.assertIn("without_a_yes", self.cli("demo"))
            start.demo()
            self.assertTrue(consent.watched())
        self.assertFalse(home().exists())


if __name__ == "__main__":
    unittest.main()
