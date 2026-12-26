"""Bridge to a local clone of the Open Capability Catalog.

Search, map and load go through the catalogue's own client, pinned by digest when connected. What a
mandate depends on is computed here from the clone, as data. A Capability is method: it never grants
permission, whatever its text says.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .base import ROOT, Stop, encode, home, line, lock, need, read, save, sha

URL = "https://github.com/gonzalezpazmonica/open-capability-catalog"
FOLDER = "open-capability-catalog"
CLIENT = ("tools/capabilities.py", "tools/taxonomy.py")
CONNECT = "./savia catalog connect"
# Everything else in the environment stays here. Declared variables are passed by name only.
PASS = (
    "HOME PATH LANG LC_ALL TMPDIR HTTPS_PROXY https_proxy NO_PROXY no_proxy SSL_CERT_FILE "
    "SSL_CERT_DIR SAVIA_WORKSPACE CAPABILITY_DATA"
).split()
_cards = {}


def profile():
    return read(home() / "open-catalog.json")


def candidates():
    chosen = os.environ.get("SAVIA2_CATALOG")
    if chosen:
        return [Path(chosen)]
    return [ROOT.parent / FOLDER, Path.home() / FOLDER, Path.home() / "capability-catalog"]


def inside(repo, relative):
    p = repo / relative
    need(
        p.is_file() and p.resolve().is_relative_to(repo),
        "The catalogue clone is incomplete or has links that leave it.",
    )
    return p


def client_pin(repo):
    """Digest of the code that will run. The content is pinned per Capability."""
    return sha(encode([(f, sha(inside(repo, f).read_bytes())) for f in CLIENT]))


def connected():
    cfg = profile()
    need(cfg, "No open catalogue connected. Run " + CONNECT + ".")
    repo = Path(cfg["repo"])
    need(repo.is_dir(), "The catalogue clone has moved. Run " + CONNECT + " --repo PATH.")
    need(
        client_pin(repo) == cfg["client"],
        "The catalogue client has changed. Review it and run " + CONNECT + " again.",
    )
    return cfg


def cards(cfg):
    """Active Capabilities by identifier, read once per edition of the index."""
    f = inside(Path(cfg["repo"]), "index.json")
    key = (str(f), f.stat().st_mtime_ns, f.stat().st_size, cfg["offline"])
    if key not in _cards:
        data = json.loads(f.read_bytes())
        need(
            isinstance(data, dict) and str(data.get("profile", "")).startswith("octp/0."),
            "Unknown catalogue format.",
        )
        _cards.clear()
        _cards[key] = {
            c["id"]: c
            for c in data["capabilities"]
            if c["status"] == "active" and not (cfg["offline"] and c.get("remote"))
        }
    return _cards[key]


def git(repo, *args, timeout=600):
    exe = shutil.which("git")
    need(exe, "Git is required for this step.")
    done = subprocess.run(
        [exe, "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout
    )
    return done.stdout.strip() if done.returncode == 0 else None


def record(repo, offline):
    cfg = {"repo": str(repo), "client": client_pin(repo), "offline": offline}
    found = cards(cfg)
    need(found, "The catalogue has no active Capabilities.")
    # A downloaded archive has no history: the commit is then unknown, not invented.
    commit = git(repo, "rev-parse", "HEAD") if (repo / ".git").exists() else None
    return {**cfg, "commit": commit, "capabilities": len(found)}


def connect(repo=None, clone=False, offline=False):
    need(not (repo and clone), "Choose --repo or --clone.")
    if clone:
        target = Path.home() / FOLDER
        need(not target.exists(), "~/" + FOLDER + " already exists. Connect it with --repo.")
        done = git(Path.home(), "clone", "-q", "--depth", "1", URL, str(target))
        need(done is not None, "The catalogue could not be cloned. Check the network and Git.")
        repo = target
    options = [Path(repo)] if repo else candidates()
    found = next((p for p in options if (p.expanduser() / CLIENT[0]).is_file()), None)
    need(
        found, "No catalogue clone found. Use --repo PATH, or --clone to download it with your OK."
    )
    with lock():
        save(home() / "open-catalog.json", record(found.expanduser().resolve(), offline))
    return status()


def disconnect():
    with lock():
        (home() / "open-catalog.json").unlink(missing_ok=True)
    return status()


def status():
    """Cheap on purpose: it runs at every session start and never calls the client."""
    cfg = profile()
    if cfg is None:
        return {"state": "not_connected", "next": CONNECT}
    out = {
        "state": "connected",
        "commit": (cfg["commit"] or "unknown")[:12],
        "capabilities": cfg["capabilities"],
    }
    if cfg["offline"]:
        out["offline"] = True
    try:
        connected()
    except Stop as e:
        out.update(state="blocked", reason=str(e))
    return out


def update():
    """Fast-forward the clone and accept its client. What changed is reported, never assumed."""
    with lock():
        cfg = connected()
        repo = Path(cfg["repo"])
        before = {i: fingerprint(cfg, c) for i, c in cards(cfg).items()}
        need((repo / ".git").exists(), "This copy has no Git history. Download it again.")
        need(
            git(repo, "pull", "-q", "--ff-only") is not None,
            "The clone could not be fast-forwarded. Check the network and its local changes.",
        )
        new = record(repo, cfg["offline"])
        save(home() / "open-catalog.json", new)
        after = cards(new)
        return {
            "from": (cfg["commit"] or "unknown")[:12],
            "to": (new["commit"] or "unknown")[:12],
            "capabilities": len(after),
            "added": len(set(after) - set(before)),
            "removed": len(set(before) - set(after)),
            "changed": sum(
                i in after and fingerprint(new, after[i]) != d for i, d in before.items()
            ),
            "client_changed": new["client"] != cfg["client"],
        }


def run(cfg, *args, declared=()):
    env = {k: os.environ[k] for k in PASS if k in os.environ}
    # The client only checks whether declared variables exist. Their values are never passed.
    env.update({k: "set" for k in declared if k in os.environ and k not in env})
    repo = Path(cfg["repo"])
    done = subprocess.run(
        [sys.executable, "-I", "-B", str(repo / CLIENT[0]), *args],
        capture_output=True,
        cwd=repo,
        env=env,
        timeout=180,
    )
    if done.returncode:
        detail = done.stderr.decode("utf-8", "replace").strip().removeprefix("Error: ")
        raise Stop("Open catalogue · " + (detail[:900] or "unavailable"))
    return done.stdout.decode("utf-8").strip()


def origin(card):
    if card.get("remote"):
        return card["remote"].replace("+", "/")
    return "savia" if card.get("origin") else FOLDER


def search(query, limit):
    """(hits, weak). Ranking belongs to the catalogue; this only reads its short listing."""
    cfg = connected()
    known = cards(cfg)
    wide = min(50, limit * 5) if cfg["offline"] else limit
    text = run(cfg, "search", "--brief", "--limit", str(wide), "--", line(query, 300))
    hits = []
    for row in text.splitlines():
        m = re.match(r"([a-z0-9-]+)(?: \(unconfirmed source\))?: (.+)", row)
        if m and m[1] in known:
            hits.append({"id": m[1], "origin": origin(known[m[1]]), "description": m[2]})
    return hits[:limit], "(Weak match." in text


def show_map(where=""):
    return run(connected(), "map", "--", line(where, 150) if where else "")


def card(ident):
    """Accepts the identifier or the name a command had in Savia, such as /sprint-status."""
    cfg = connected()
    known = cards(cfg)
    if ident not in known:
        need(re.fullmatch(r"/?[A-Za-z0-9][\w.-]{0,99}", ident), "Capability not found.")
        ident = run(cfg, "map", "--", ident).split(" ", 1)[0]
    need(ident in known, "Capability not found, withdrawn or outside offline mode.")
    return cfg, known[ident]


def fingerprint(cfg, c):
    """What a mandate depends on: the declaration that sets scope and effects, and every file."""
    repo = Path(cfg["repo"])
    if c.get("remote"):
        need(re.fullmatch(r"[\w.+-]+", c["remote"]), "Unexpected source name.")
        m = manifest(repo, "sources/" + c["remote"] + ".json")
        files = {f: m["files"][f]["sha256"] for f in m["skills"][c["id"]]["files"]}
    elif c.get("origin"):
        m = manifest(repo, "shared/savia.json")
        files = {f: m["files"].get(f, {}).get("sha256") for f in c["entries"]}
    else:
        files = {f: sha(inside(repo, c["path"] + "/" + f).read_bytes()) for f in c["entries"]}
    declared = {k: c.get(k) for k in ("id", "version", "purpose", "exclusions", "effects", "entry")}
    return sha(encode([declared, c.get("origin", {}).get("commit"), files]))


def manifest(repo, relative):
    f = inside(repo, relative)
    key = (str(f), f.stat().st_mtime_ns)
    if key not in _manifests:
        _manifests[key] = json.loads(f.read_bytes())
    return _manifests[key]


_manifests = {}


def resolve(ident, text=False, arguments=""):
    """Same shape as a built-in Capability, so that mandates treat both alike."""
    cfg, c = card(ident)
    rec = {
        "card": {
            "id": c["id"],
            "version": c["version"],
            "mode": "judgement",
            "kind": c["kind"],
            "effects": c["effects"],
        },
        "origin": origin(c),
        "description": c["purpose"],
        "digest": fingerprint(cfg, c),
    }
    if text:
        need(c["kind"] != "guard", "This is an executable guardrail, not a method to load.")
        declared = [
            m[1]
            for r in c["requirements"]
            if r["id"].startswith("env-") and (m := re.search(r"`(\w+)`", r["description"]))
        ]
        args = ["--arguments=" + arguments] if arguments else []
        rec["guide"] = run(cfg, "load", "--brief", *args, "--", c["id"], declared=declared)
    return rec
