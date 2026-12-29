"""An isolated end-to-end rehearsal, and the check of what it needs."""

import os
import subprocess
import tempfile

from . import brains, catalog, jobs, memory, proposals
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


def accept(asked):
    """The yes of an invented person to what was just proposed."""
    (row,) = asked["proposals"]
    (done,) = proposals.approve([(row["id"], row["digest"])])["approved"]
    need(done["verified"], "What was approved was not saved.")
    return done


def demo():
    """A throwaway destination. Never reads the usual profile or sends content to a client."""
    # Its person is invented, so the hook of Claude Code has no yes to check in here.
    names = ("SAVIA2_HOME", "SAVIA2_PROJECT", "CLAUDECODE")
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
            brains.put("main", {"kind": "own"}, True)
            first = [{"text": "The workshop will be on Tuesday.", "source": "trial:minutes-a"}]
            asked = memory.remember(first)
            need(not memory.search("workshop")["references"], "It was saved without a yes.")
            note = accept(asked)["observe"][0]["record_id"]
            need(accept(memory.remember(first))["already_recorded"], "Idempotency failed.")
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
            evidence = ["c1=Line 1 has Tuesday and minutes A."]
            lesson = jobs.review(job, digest, "s2-reviewer", evidence)["learned"]
            need(jobs.show(job)["valid"], "The review rehearsal failed.")
            asked = memory.change(
                [{"text": "The workshop will be on Thursday.", "source": "trial:minutes-b"}],
                note,
                1,
                "New invitation",
            )
            need("untrusted_text" in memory.view(note), "It was corrected without a yes.")
            new = accept(asked)["observe"][0]["record_id"]
            need(
                not jobs.show(job)["valid"] and memory.view(note)["state"] == "withdrawn",
                "A conclusion stayed valid after losing its source.",
            )
            need(not memory.experience("meeting-agreements"), "It learned without a yes.")
            accept(lesson)
            need(memory.experience("meeting-agreements"), "The review left no lesson.")
            need("Thursday" in memory.view(new)["untrusted_text"], "The correction failed.")
            asked = memory.change([], new, 1, "End of the trial")
            need(memory.search("Thursday")["references"], "It was withdrawn without a yes.")
            accept(asked)
            need(not memory.search("Thursday")["references"], "Search kept a withdrawn note.")
            return dict(
                report,
                cortex="propose, approve, search, deduplicate, correct, withdraw and learn verified",
                without_a_yes="nothing was saved, corrected, withdrawn or learned",
                review="simulated, invalidated when its source was withdrawn",
                real_data_used=False,
            )
    finally:
        os.environ.pop("SAVIA2_HOME", None)
        os.environ.update({k: v for k, v in previous.items() if v is not None})
