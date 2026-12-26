"""Session start without model calls, and an isolated end-to-end rehearsal."""

import os
import shutil
import subprocess
import sys
import tempfile

from . import catalog, jobs, memory, open_catalog
from . import transport as ct
from .base import ROOT, VERSION, Stop, home, need


def probe():
    try:
        p = subprocess.run(
            ct.node()
            + [
                "--input-type=module",
                "-e",
                "import {DatabaseSync} from 'node:sqlite'\n"
                "const [a,b]=process.versions.node.split('.').map(Number)\n"
                "if (a<22 || (a===22 && b<16)) process.exit(1)\n"
                'const d=new DatabaseSync(":memory:")\n'
                'd.exec("CREATE VIRTUAL TABLE test USING fts5(text)")\n'
                "d.close()\nconsole.log(process.version)",
            ],
            capture_output=True,
            timeout=5,
            env={"PATH": os.defpath},
        )
        if p.returncode == 0:
            return p.stdout.decode().strip()
    except (Stop, OSError, subprocess.TimeoutExpired):
        pass
    return None


def start():
    try:
        cfg = ct.configuration()
        brief = ct.status(cfg)
        brief.pop("capacity", None)
        if brief["state"] == "new" and probe() is None:
            brief["dependency"] = "Install Node.js 22.16+ with SQLite FTS5."
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired, KeyError) as e:
        brief = {
            "state": "blocked",
            "reason": str(e) if isinstance(e, Stop) else "Check the connection.",
        }
    info = {
        "savia2": VERSION,
        "cortex": brief,
        "local_capabilities": len(catalog.browse()),
        "open_catalog": open_catalog.status(),
        "open_tasks_not_revalidated": jobs.pending(),
        "model_called": False,
    }
    if os.getenv("ANTHROPIC_API_KEY"):
        info["warning"] = "ANTHROPIC_API_KEY is set. Check how your client bills."
    return info


def doctor():
    node = probe()
    status = start()
    db = catalog.registry()
    for item in catalog.browse():
        catalog.live(item["id"], db)
    ct.signature(ct.ENGINE)
    return {
        **status,
        "python": sys.version.split()[0],
        "node_with_fts5": node,
        "claude_in_path": bool(shutil.which("claude")),
        "private_state": str(home()),
        "instruction_bytes": (ROOT / "CLAUDE.md").stat().st_size,
        "digests_checked": True,
        "cortex_ready": bool(node and status["cortex"]["state"] != "blocked"),
    }


def demo():
    """A throwaway destination. Never reads the usual profile or sends content to a client."""
    previous = os.environ.get("SAVIA2_HOME")
    try:
        with tempfile.TemporaryDirectory(prefix="savia2-") as directory:
            os.environ["SAVIA2_HOME"] = directory
            res = catalog.compute((ROOT / "examples/view.json").read_bytes())
            proof = res["result"]["facts"][0]["object"]
            need(proof == "basic", "The dated check failed.")
            report = {"view": proof, "model_called": False, "temporary_state": True}
            if not probe():
                return dict(report, cortex="skipped, Node.js 22.16+ with FTS5 is needed")
            first = [{"text": "The workshop will be on Tuesday.", "source": "trial:minutes-a"}]
            note = memory.change(first)["observe"][0]["record_id"]
            need(memory.change(first)["already_recorded"], "Idempotency failed.")
            need(memory.search("workshop")["references"][0]["record_id"] == note, "Search failed.")
            job = jobs.create(
                "meeting-agreements",
                "Prepare the workshop minutes",
                ["State date and origin."],
                [note],
            )["id"]
            jobs.delegate(job)
            dest = home() / "minutes.md"
            dest.write_text("The workshop will be on Tuesday. Trial source A.\n", encoding="utf-8")
            digest = jobs.deliver(job, dest)["sha256"]
            jobs.review(job, digest, "s2-reviewer", ["c1=Line 1 has Tuesday and minutes A."])
            need(jobs.show(job)["valid"], "The review rehearsal failed.")
            updated = memory.change(
                [{"text": "The workshop will be on Thursday.", "source": "trial:minutes-b"}],
                note,
                1,
                "New invitation",
            )
            new = updated["observe"][0]["record_id"]
            need(
                not jobs.show(job)["valid"] and memory.view(note)["state"] == "withdrawn",
                "A conclusion stayed valid after losing its source.",
            )
            need("Thursday" in memory.view(new)["untrusted_text"], "The correction failed.")
            memory.change([], new, 1, "End of the trial")
            need(not memory.search("workshop")["references"], "Search kept a withdrawn note.")
            return dict(
                report,
                cortex="add, search, deduplicate, correct and withdraw verified",
                review="simulated, invalidated when its source was withdrawn",
                real_data_used=False,
            )
    finally:
        if previous is None:
            os.environ.pop("SAVIA2_HOME", None)
        else:
            os.environ["SAVIA2_HOME"] = previous
