"""The Open Capability Catalog in use.

Search, map and load belong to the catalogue's own client: when it improves, so do the answers here.
What a mandate depends on is computed from the files, as data. A Capability is method: it never
grants permission, whatever its text says.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from . import components, mcp
from .base import Stop, encode, line, need, sha, visible

FOLDER = "open-capability-catalog"
CLIENT = "tools/capabilities.py"
SETUP = "./savia setup"
# Everything else in the environment stays here. Declared variables are passed by name only.
PASS = (
    "HOME PATH LANG LC_ALL TMPDIR HTTPS_PROXY https_proxy NO_PROXY no_proxy SSL_CERT_FILE "
    "SSL_CERT_DIR SAVIA_WORKSPACE CAPABILITY_DATA"
).split()
_cards = {}
_manifests = {}


def available():
    return "catalog" in components.state()["in_use"]


def inside(repo, relative):
    p = repo / relative
    need(
        p.is_file() and p.resolve().is_relative_to(repo),
        "The catalogue is incomplete or has links that leave it.",
    )
    return p


def connected():
    entry = components.ready("catalog")
    need(entry, "No open catalogue in use. Run " + SETUP + ".")
    return {
        "repo": entry["path"],
        "offline": bool(entry.get("offline")),
        "managed": entry["source"] == "managed",
    }


def intact(cfg, *paths):
    """The text of an adopted edition is the one its commit has, not only its code."""
    if cfg.get("managed"):
        same = components.git(
            "-C", cfg["repo"], "diff", "--quiet", "HEAD", "--", *paths, seconds=30
        )
        need(
            same is not None,
            "The adopted edition of the catalogue was altered. "
            "Run ./savia component update catalog.",
        )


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


def tools(cfg):
    """Programs of the catalogue that answer without a model. An edition without them is fine."""
    return {
        i: c
        for i, c in cards(cfg).items()
        if c["kind"] == "tool" and not c.get("remote") and type(c.get("tool")) is dict
    }


def program(cfg, c):
    """Its text, its sample and what it must print, as the index of this edition says."""
    if cfg.get("managed"):
        intact(cfg, "index.json", c["path"])
    repo, t = Path(cfg["repo"]), c["tool"]
    need(t["file"] in ("tool.py", "tool.sh"), "Unknown kind of tool.")
    code = inside(repo, f"{c['path']}/{t['file']}").read_bytes()
    expected = inside(repo, c["path"] + "/expected.txt").read_bytes()
    need(
        (sha(code), sha(expected)) == (t["sha256"], t["expected"]),
        "The tool is not the one its index declares.",
    )
    need(
        type(t["sample"]) is list and all(type(a) is str for a in t["sample"]),
        "Its sample is not valid.",
    )
    files = {
        f.removeprefix("sample/"): inside(repo, f"{c['path']}/{f}").read_bytes()
        for f in c["entries"]
        if f.startswith("sample/")
    }
    return code.decode("utf-8"), expected, files


def environment(cfg, declared=()):
    env = {k: os.environ[k] for k in PASS if k in os.environ}
    # The client only checks whether declared variables exist. Their values are never passed.
    env.update({k: "set" for k in declared if k in os.environ and k not in env})
    return {**env, **cfg.get("env", {})}


def command(cfg, *args):
    # Compiled files next to the source are ignored: nobody has checked them.
    plain = ["-I", "-B", "-X", "pycache_prefix=" + os.path.join(os.devnull, "none")]
    return [sys.executable, *plain, str(Path(cfg["repo"]) / CLIENT), *args]


def server(cfg=None):
    cfg = cfg or connected()
    return mcp.Session(command(cfg, "mcp"), cfg["repo"], environment(cfg), 120)


def run(cfg, *args, declared=(), seconds=180):
    done = subprocess.run(
        command(cfg, *args),
        capture_output=True,
        cwd=cfg["repo"],
        env=environment(cfg, declared),
        timeout=seconds,
    )
    if done.returncode:
        detail = done.stderr.decode("utf-8", "replace").strip().removeprefix("Error: ")
        raise Stop("Open catalogue · " + (detail[:900] or "unavailable"))
    return done.stdout.decode("utf-8").strip()


def origin(card):
    if card.get("remote"):
        return card["remote"].replace("+", "/")
    return "savia" if card.get("origin") else FOLDER


def search(query, limit, said=None):
    return ranked(connected(), query, limit, said)


def ranked(cfg, query, limit, said=None):
    """(hits, note). Ranking belongs to the catalogue; this only reads its short listing and its notice."""
    known = cards(cfg)
    wide = min(50, limit * 5) if cfg["offline"] else limit
    own = ("--said", line(said, 300)) if said else ()
    text = run(cfg, "search", "--brief", "--limit", str(wide), *own, "--", line(query, 300))
    hits = []
    for row in text.splitlines():
        # The first word says which one it is. The marks after it may change with each edition, so
        # an unknown one never hides a result.
        head, _, description = row.partition(": ")
        ident, *marks = head.split(" ")
        if ident in known and description:
            hit = {"id": ident, "origin": origin(known[ident]), "description": description}
            if known[ident]["kind"] == "tool":
                hit["kind"] = "tool"
            if "[route]" in marks:
                hit["route"] = "declares a tool for its mechanical part"
            hits.append(hit)
    note = (
        "translate"
        if text.startswith("TRANSLATE FIRST")
        else "weak"
        if "(Weak match." in text
        else ""
    )
    return hits[:limit], note


# The lines of a plan that name a job: "1? JOB", "+ ID (~12) for: JOB; JOB", "* ID fits: JOB. …"
ASKED = re.compile(r"\d+\? (.*)")
OPTION = re.compile(r" +\d+[a-h] (\S+) \((.*?)\): (.*)")
SETTLED = re.compile(r"(\+|~ Does not fit now:|\*) (\S+) (?:\(~\d+\) for|fits): (.*)")
MEANS = {"+": "sure match", "~": "does not fit in the budget", "*": "unconfirmed source"}


def plan(goal, jobs, done, retired=()):
    """Candidates for each job, from `evolve --plan`. It moves nothing: choosing is another step.

    The assistant writes the jobs. Only the plan is ever asked for, and every text goes glued to
    its option or behind `--`, so none can become another option.
    """
    need(1 <= len(jobs) <= 4, 'Give from one to four jobs, each as --job "field: job".')
    need(done.strip(), "Give the observable finish line with --done-when.")
    goal, done = " ".join(line(goal, 400).split()), " ".join(line(done, 300).split())
    jobs = [" ".join(line(j, 200).split()) for j in jobs]
    # The catalogue answers without the field when it knows it.
    names = {n: j for j in jobs for n in (j, j.partition(":")[2].strip())}
    need(all(re.match(r"[^:]*\w[^:]*: ?\S", j) for j in jobs), 'Write each job as "field: job".')
    need(len(names) == 2 * len(jobs), "Two jobs are the same.")
    cfg = connected()
    # An empty folder as project: what is active elsewhere does not change the answer.
    with components.sandbox() as empty:
        options = [f"--done-when={done}", f"--project={empty}", *(f"--job={j}" for j in jobs)]
        try:
            text = run(cfg, "evolve", "--plan", *options, "--", goal, seconds=100)
        except subprocess.TimeoutExpired:
            raise Stop("The open catalogue did not answer in time. Go on without a plan.") from None
        except Stop as e:
            why = str(e).splitlines()[-1].removeprefix("Open catalogue · ")[:300]
            raise Stop("Open catalogue · no plan: " + why) from None
    return {"done_when": done, **planned(cfg, text, jobs, names, retired)}


def planned(cfg, text, jobs, names, retired):
    """Reads the answer as data. Marks stay as they come, also those of a later edition."""
    known, rows, now = cards(cfg), {j: {"job": j, "candidates": []} for j in jobs}, None
    seen, notes, hidden = set(), [], set()

    def named(rest, several=False):
        start = r"(?:^|; )" if several else "^"
        found = [n for n in names if re.search(start + re.escape(n) + r"(?=$|; |\. | \()", rest)]
        found = sorted(found, key=len, reverse=True)[: None if several else 1]
        seen.update(names[n] for n in found)
        return found

    def put(job, ident, marks, description=""):
        if ident not in known or ident in retired:
            hidden.add("retired here" if ident in retired else "not available")
            return
        c = known[ident]
        row = {"id": ident, "origin": origin(c), "marks": [m for m in marks if m[:1] != "~"]}
        row["description"] = description or c["purpose"][:100]
        rows[job]["candidates"].append({k: v for k, v in row.items() if v})

    # Only a line feed ends a line, and no hidden character goes on.
    clean = ["".join(c for c in r if visible(c)) for r in text.split("\n")]
    need(clean[0].startswith("Plan from state"), "The open catalogue answered in another shape.")
    for r in clean[1:]:
        if m := ASKED.fullmatch(r):
            now = next(iter(named(m[1])), None)
            if now and (why := re.match(r" \((.*?)\)(?:$|\. )", m[1][len(now) :])):
                rows[names[now]]["why"] = why[1]
        elif (m := OPTION.fullmatch(r)) and now:
            put(names[now], m[1], m[2].split(", "), m[3])
        elif m := SETTLED.fullmatch(r):
            for job in {names[n] for n in named(m[3], m[1] == "+")}:
                put(job, m[2], [MEANS[m[1][0]]])
        elif r.startswith("! "):
            notes.append(r[2:])
    need(notes or len(seen) == len(jobs), "The open catalogue answered in another shape.")
    notes += [f"Some candidates are hidden: {h}." for h in sorted(hidden)]
    if cfg["offline"]:
        notes.append("Offline mode: candidates that need a download are not shown.")
    return {
        "jobs_without_authority": list(rows.values()),
        "without_candidates": [j for j in jobs if not rows[j]["candidates"]],
        **({"notes": notes} if notes else {}),
    }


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


def fingerprint(cfg, c, check=False):
    """What a mandate depends on: the declaration that sets scope and effects, and every file."""
    if check:
        shared = [f"shared/savia/{f}" for f in c["entries"]] if c.get("origin") else []
        intact(cfg, "index.json", "sources", c["path"], *(shared if not c.get("remote") else []))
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
        "digest": fingerprint(cfg, c, check=True),
    }
    if text:
        need(c["kind"] != "guard", "This is an executable guardrail, not a method to load.")
        need(c["kind"] != "tool", f"This is a tool. Use ./savia tool bring {c['id']}.")
        declared = [
            m[1]
            for r in c["requirements"]
            if r["id"].startswith("env-") and (m := re.search(r"`(\w+)`", r["description"]))
        ]
        args = ["--arguments=" + arguments] if arguments else []
        rec["guide"] = run(cfg, "load", "--brief", *args, "--", c["id"], declared=declared)
    return rec
