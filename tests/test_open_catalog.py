"""The connection to the open catalogue, with a synthetic clone and, if there is one, a real one."""

import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from test_savia import Fresh

from s2 import catalog as cat
from s2 import jobs as j
from s2 import open_catalog as oc
from s2 import start
from s2.base import Stop, encode, home

# Same commands and output shape as the catalogue's client. The real one is tested below.
STUB = '''"""Synthetic client."""
import json, os, sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
caps = {c["id"]: c for c in json.loads((root / "index.json").read_text())["capabilities"]}
op, *rest = sys.argv[1:]
last = rest[-1] if rest else ""
if op == "search":
    for c in caps.values():
        print(c["id"] + ": " + c["purpose"])
    print("(Weak match. Look at the map.)")
elif op == "map":
    ident = "demo-method" if last == "/former-name" else last
    if ident not in caps:
        sys.exit("Error: there is no such Capability")
    print(ident + " \u2014 purpose")
elif op == "load":
    print((root / caps[last]["path"] / "SKILL.md").read_text())
    print("TOKEN", os.environ.get("DEMO_TOKEN"), "OTHER", os.environ.get("OTHER_SECRET"))
'''


def card(ident, **extra):
    return {
        "id": ident,
        "version": "1.0.0",
        "purpose": "Synthetic method for parsley.",
        "kind": "skill",
        "status": "active",
        "effects": [],
        "exclusions": [],
        "requirements": [],
        "entry": "SKILL.md",
        "entries": ["SKILL.md"],
        "path": "capabilities/x/y/" + ident,
        **extra,
    }


class Synthetic(Fresh):
    def setUp(self):
        super().setUp()
        self.repo = (self.root / "clone").resolve()
        (self.repo / "tools").mkdir(parents=True)
        (self.repo / "sources").mkdir()
        (self.repo / "tools/capabilities.py").write_text(STUB)
        (self.repo / "tools/taxonomy.py").write_text("")
        (self.repo / "sources/a+b.json").write_text(
            '{"files":{"SKILL.md":{"sha256":"00"}},"skills":{"far-method":{"files":["SKILL.md"]}}}'
        )
        token = {"id": "env-demo-token", "description": "Environment variable `DEMO_TOKEN`."}
        self.caps = [
            card("demo-method", requirements=[token]),
            card("far-method", remote="a+b"),
            card("old-method", status="withdrawn"),
            card("demo-guard", kind="guard"),
        ]
        for c in self.caps:
            self.write(c["id"], "Do the thing.")
        self.index()

    def write(self, ident, text):
        p = self.repo / "capabilities/x/y" / ident / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def index(self):
        f = self.repo / "index.json"
        f.write_text(json.dumps({"profile": "octp/0.2-draft", "capabilities": self.caps}))
        oc._cards.clear()

    def order(self, cap="demo-method"):
        return j.create(cap, "Goal", ["Date"])["id"]

    def test_without_a_connection_it_says_so(self):
        self.assertEqual(cat.search("parsley")["open_catalog"], "not_connected")
        self.assertRaises(Stop, cat.resolve, "demo-method")
        self.assertRaises(Stop, oc.connect, self.root)
        self.assertFalse(home().exists())

    def test_connect_search_and_load(self):
        self.assertEqual(oc.connect(self.repo)["capabilities"], 3)
        found = cat.search("parsley")
        self.assertEqual([r["origin"] for r in found["results"]], [oc.FOLDER, "a/b", oc.FOLDER])
        self.assertIn("hint", found)
        self.assertEqual(cat.search("meeting minutes", 1)["results"][0]["origin"], "local")
        with patch.dict(os.environ, {"DEMO_TOKEN": "s3cret", "OTHER_SECRET": "x"}):
            text = cat.show("/former-name")["guide_without_authority"]
        self.assertIn("TOKEN set OTHER None", text)
        for ident in ("old-method", "demo-guard", "../x", "--help"):
            self.assertRaises(Stop, cat.show, ident)
        self.assertLess(len(encode(start.start())), 700)

    def test_offline_hides_downloads(self):
        self.assertEqual(oc.connect(self.repo, offline=True)["capabilities"], 2)
        self.assertRaises(Stop, cat.resolve, "far-method")
        self.assertNotIn("far-method", str(cat.search("parsley")))

    def test_changed_client_never_runs(self):
        oc.connect(self.repo)
        with (self.repo / "tools/capabilities.py").open("a") as f:
            f.write("\n# changed\n")
        self.assertEqual(oc.status()["state"], "blocked")
        self.assertRaises(Stop, cat.search, "parsley")
        self.assertRaises(Stop, cat.resolve, "demo-method")
        self.assertEqual(oc.connect(self.repo)["state"], "connected")

    def test_mandate_follows_the_exact_method(self):
        oc.connect(self.repo)
        ident = self.order()
        self.assertIn("Do the thing.", j.delegate(ident)["package"]["method"])
        self.write("demo-method", "Do something else.")
        self.assertRaises(Stop, j.deliver, ident, self.dest)
        self.assertEqual(j.outdated()["review"], [ident])
        self.write("demo-method", "Do the thing.")
        self.assertTrue(j.show(ident)["valid"])
        Path(j.load(ident)["capability"]["method"]["file"]).write_text("tampered")
        self.assertFalse(j.show(ident)["valid"])

    def test_long_method_travels_by_reference(self):
        self.write("demo-method", "Do the thing.\n" * 2000)
        oc.connect(self.repo)
        out = j.delegate(self.order())
        self.assertLess(out["bytes"], j.PACKET)
        self.assertIn("Do the thing.", Path(out["package"]["method"]["read"]).read_text())

    def test_retire_and_restore(self):
        oc.connect(self.repo)
        ident = self.order()
        event = cat.edit("retire", "/former-name", reason="Not for us")
        self.assertEqual(event["id"], "demo-method")
        for alias in ("demo-method", "/former-name"):
            self.assertRaises(Stop, cat.resolve, alias)
        self.assertNotIn("demo-method", str(cat.search("parsley")))
        self.assertFalse(j.show(ident)["valid"])
        cat.edit("restore", "demo-method", event["digest"], "Reviewed")
        self.assertEqual(cat.resolve("demo-method")["digest"], event["digest"])
        self.assertFalse(j.show(ident)["valid"])

    def test_link_that_leaves_the_clone(self):
        p = self.repo / "capabilities/x/y/demo-method/SKILL.md"
        p.unlink()
        p.symlink_to(self.dest)
        oc.connect(self.repo)
        self.assertRaises(Stop, cat.resolve, "demo-method")

    def test_update_reports_what_changed(self):
        def git(where, *args):
            who = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
            subprocess.run(["git", *who, *args], cwd=where, check=True, capture_output=True)

        git(self.repo, "init", "-b", "main")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "one")
        copy = self.root / "copy"
        git(self.root, "clone", str(self.repo), str(copy))
        oc.connect(copy)
        ident = self.order()
        self.write("demo-method", "Better method.")
        self.write("new-method", "New.")
        self.caps.append(card("new-method"))
        self.index()
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "two")
        out = self.cli("catalog", "update")
        self.assertEqual((out["added"], out["removed"], out["changed"]), (1, 0, 1))
        self.assertFalse(out["client_changed"])
        self.assertEqual(out["review"], [ident])
        self.assertEqual(self.cli("catalog", "disconnect")["state"], "not_connected")


REAL = next((p for p in oc.candidates() if (p / oc.CLIENT[0]).is_file()), None)


@unittest.skipUnless(REAL, "No clone of open-capability-catalog. Set SAVIA2_CATALOG")
class Real(Fresh):
    """Only what comes in the clone: no downloads, and a workspace of its own."""

    def setUp(self):
        super().setUp()
        data = str(self.root / "client")
        env = patch.dict(os.environ, {"CAPABILITY_DATA": data, "SAVIA_WORKSPACE": data + "/savia"})
        env.start()
        self.addCleanup(env.stop)
        oc.connect(REAL, offline=True)

    def test_search_load_and_delegate(self):
        hits = cat.search("debug intermittent error")["results"]
        self.assertIn("debug-root-cause", [h["id"] for h in hits])
        self.assertIn("debug-root-cause", oc.show_map("software"))
        ident = j.create("debug-root-cause", "Find the cause", ["Proof"])["id"]
        self.assertIn("root cause", str(j.delegate(ident)["package"]["method"]))
        self.assertTrue(j.show(ident)["valid"])

    def test_savia_command_by_its_former_name(self):
        rec = cat.show("/sprint-status")
        self.assertEqual(
            (rec["card"]["id"], rec["origin"]), ("savia-command-sprint-status", "savia")
        )

    def test_every_capability_can_be_pinned(self):
        cfg = oc.connect(REAL) and oc.connected()
        known = oc.cards(cfg)
        self.assertEqual(len({oc.fingerprint(cfg, c) for c in known.values()}), len(known))
        self.assertFalse(set(cat.index()) & set(known))


if __name__ == "__main__":
    unittest.main()
