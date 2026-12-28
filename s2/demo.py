"""An isolated end-to-end rehearsal, and the check of what it needs."""

import os
import subprocess
import tempfile

from . import brains, catalog, jobs, memory
from . import transport as ct
from .base import ROOT, Stop, home, need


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


def demo():
    """A throwaway destination. Never reads the usual profile or sends content to a client."""
    names = ("SAVIA2_HOME", "SAVIA2_PROJECT")
    previous = {k: os.environ.pop(k, None) for k in names}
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
            brains.put("main", {"kind": "own"}, True)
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
            need(memory.experience("meeting-agreements"), "The review left no lesson.")
            need("Thursday" in memory.view(new)["untrusted_text"], "The correction failed.")
            memory.change([], new, 1, "End of the trial")
            need(not memory.search("Thursday")["references"], "Search kept a withdrawn note.")
            return dict(
                report,
                cortex="add, search, deduplicate, correct, withdraw and learn verified",
                review="simulated, invalidated when its source was withdrawn",
                real_data_used=False,
            )
    finally:
        os.environ.pop("SAVIA2_HOME", None)
        os.environ.update({k: v for k, v in previous.items() if v is not None})
