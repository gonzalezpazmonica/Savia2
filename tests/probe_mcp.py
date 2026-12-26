"""Optional test of the full Cortex repository against a temporary synthetic database."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from s2 import memory as m
from s2 import transport as ct
from s2.base import Stop, home, need


def test(repo):
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="s2-mcp-") as root:
        os.environ["SAVIA2_HOME"] = root
        ct.init(ct.configuration())
        d = home() / "cortex"
        ct.switch(
            repo=repo,
            database=d / "cortex.sqlite",
            scope_file=d / "scope.json",
            keys=d / "state",
            mcp=True,
        )
        a = m.change([{"text": "The workshop will be on Monday", "source": "trial:a"}])
        ident = a["observe"][0]["record_id"]
        for rank in [True, False]:
            need(
                m.search("workshop", rank=rank)["references"][0]["record_id"] == ident,
                "Search failed.",
            )
        b = m.change(
            [{"text": "The workshop will be on Tuesday", "source": "trial:b"}],
            ident,
            1,
            "New minutes",
        )
        need(m.view(ident)["state"] == "withdrawn", "The earlier note is still served.")
        new = b["observe"][0]["record_id"]
        need("Tuesday" in m.view(new)["untrusted_text"], "Reading through MCP failed.")
        need(m.change([], new, 1, "End of the trial")["verified"], "Withdrawal pending.")
        need(not m.search("workshop")["references"], "Search still returns the note.")
        need(m.backup()["watermark"].startswith("2:"), "Wrong withdrawal mark.")
        print("Correct. MCP read, add, change, withdraw and backup with synthetic data.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo", required=True, help="Trusted local copy of Savia Cortex with MCP installed"
    )
    try:
        test(parser.parse_args().repo)
    except Stop as e:
        sys.exit(str(e))
