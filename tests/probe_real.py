"""Optional test against real copies of Savia Cortex and Savia Vaults, with synthetic data.

It runs the code of those copies. Use trusted ones, with their dependencies installed.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from s2 import components, contracts, proposals
from s2 import memory as m
from s2 import transport as ct
from s2.base import Stop, home, need


def yes(done):
    (row,) = done["proposals"]
    return proposals.approve([(row["id"], row["digest"])])["approved"][0]


def cycle(word):
    first = yes(m.remember([{"text": f"The {word} is on Monday", "source": "trial:a"}]))
    need(first["verified"], "A note was not saved.")
    ident = first["observe"][0]["record_id"]
    for rank in (True, False):
        need(m.search(word, rank=rank)["references"], "Search failed.")
    new = [{"text": f"The {word} is on Tuesday", "source": "trial:b"}]
    second = yes(m.change(new, ident, 1, "New minutes"))["observe"][0]["record_id"]
    need(m.view(ident)["state"] == "withdrawn", "The earlier note is still served.")
    need("Tuesday" in m.view(second)["untrusted_text"], "Reading failed.")
    need(m.recall(word)["notes"][0]["text"].endswith("Tuesday"), "Recall failed.")
    yes(m.change([], second, 1, "End of the trial"))
    need(not m.search("Tuesday")["references"], "Search still returns the note.")


def cortex(repo):
    repo = Path(repo).resolve()
    need(components.use("cortex", repo=repo), "Not adopted.")
    ct.prepare()
    cycle("workshop")
    offered = components.state()["in_use"]["cortex"]["tools"]
    need("cortex_find" in offered, "Its MCP server does not answer. Install its dependencies.")
    # The same, without the fast adapter: only the public interfaces of Cortex.
    components.update_state(lambda d: d["in_use"]["cortex"].update(mcp=True))
    cycle("meeting")
    need(m.backup()["watermark"].startswith("4:"), "Wrong withdrawal mark.")
    print("Cortex: contract met, by adapter and by MCP.", len(offered), "tools.")


def vaults(repo):
    dome = home() / "a dome"
    dome.mkdir()
    server = [
        "node",
        str(Path(repo).resolve() / "dist/cli/index.js"),
        "serve",
        "--transport",
        "mcp",
    ]
    ct.attach("dome", "dome", True, command=[*server, "--path", str(dome)])
    cycle("workshop")
    with ct.server(ct.configuration()) as s:
        offered = s.tools()
    print("Savia Vaults: contract met.", len(offered), "tools.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", help="Copy of open-capability-catalog")
    parser.add_argument("--cortex", help="Copy of savia-cortex, after npm ci")
    parser.add_argument("--vaults", help="Copy of projects/savia-vaults, after npm run build")
    a = parser.parse_args()
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix="s2-real-") as root:
            os.environ["SAVIA2_HOME"] = str(Path(root).resolve())
            if a.catalog:
                got = contracts.catalog(Path(a.catalog).resolve())
                print("Catalogue: contract met.", got["capabilities"], "Capabilities.")
            if a.cortex:
                cortex(a.cortex)
            if a.vaults:
                vaults(a.vaults)
    except Stop as e:
        sys.exit("Failed: " + str(e))
