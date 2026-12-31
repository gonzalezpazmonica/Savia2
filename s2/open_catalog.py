"""The Open Capability Catalog in use.

Search, map and load belong to the catalogue's own client: when it improves, so do the answers here.
Its state only moves through `choose` and `outcome`, one choice at a time, with the yes of the person.
What a mandate depends on is computed from the files, as data. A Capability is method: it never
grants permission, whatever its text says.
"""

import contextlib
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

from . import components, consent, mcp
from .base import Stop, encode, home, line, lock, need, private, read, save, sha, utc, visible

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


def ceiling(cfg, folder):
    """The catalogue, told that Git may not climb above this folder to look for a project."""
    env = cfg.get("env", {})
    tops = (env.get("GIT_CEILING_DIRECTORIES"), str(folder.parent))
    return {**cfg, "env": {**env, "GIT_CEILING_DIRECTORIES": os.pathsep.join(filter(None, tops))}}


@contextlib.contextmanager
def nowhere(cfg):
    """(catalogue, empty folder): what starts there counts for no project, not even for a
    repository that holds the temporary files. `server` does the same with the folder it gets."""
    with components.sandbox() as empty:
        yield ceiling(cfg, empty), empty


def server(cfg=None, cwd=None):
    cfg = cfg or connected()
    if cwd:
        cfg = ceiling(cfg, cwd)
    return mcp.Session(command(cfg, "mcp"), cwd or cfg["repo"], environment(cfg), 120)


def run(cfg, *args, declared=(), seconds=180):
    # A load notes in the state of a project that the method was read, and with no --project that
    # is the folder it starts in: an empty one, so that it counts for none.
    with nowhere(cfg) if args[0] == "load" else contextlib.nullcontext((cfg, None)) as (cfg, empty):
        done = subprocess.run(
            command(cfg, *args),
            capture_output=True,
            cwd=empty or cfg["repo"],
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
    with nowhere(cfg) as (alone, empty):
        options = [f"--done-when={done}", f"--project={empty}", *(f"--job={j}" for j in jobs)]
        words = ("Go on without a plan.", "no plan")
        rows = evolved(alone, words, "--plan", *options, "--", goal)
    out = {"done_when": done, **planned(cfg, rows, jobs, names, retired)}
    pid = "g-" + secrets.token_hex(4)
    with lock():
        kept = {"goal": goal, "done_when": done, "jobs": out["jobs_without_authority"]}
        save(record(pid), {**kept, "asks": {}, "log": []})
    return {"plan": pid, **out}


def evolved(cfg, words, *args):
    """The lines of one answer of `evolve`, without hidden characters. A failure is one line."""
    late, failed = words
    try:
        text = run(cfg, "evolve", *args, seconds=100)
    except subprocess.TimeoutExpired:
        raise Stop("The open catalogue did not answer in time. " + late) from None
    except (Stop, OSError) as e:
        why = str(e).splitlines()[-1].removeprefix("Open catalogue · ")[:300]
        raise Stop(f"Open catalogue · {failed}: {why}") from None
    # Only a line feed ends a line, and no hidden character goes on.
    return ["".join(c for c in r if visible(c)) for r in text.split("\n")]


def planned(cfg, clean, jobs, names, retired):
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
        row["description"] = description or flat(c["purpose"])[:100]
        rows[job]["candidates"].append({k: v for k, v in row.items() if v})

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


# The rest of the cycle. A plan shown is kept here; its state in the catalogue belongs to an empty
# folder of its own, so that nothing of the person's repositories moves.
PLANS, NONE = "evolve", "none"
# What the person says, and what the catalogue understands. It has no word for "partly".
RESULTS = {
    "worked": ("it worked", "ok"),
    "failed": ("it did not work", "fail"),
    "partly": ("partly", None),
}
ASK = (
    "Nothing has changed. Ask with AskUserQuestion, header the id, one line in their language and "
    "below it only this exact text, with three options starting with ✓ (yes), ✎ (change) and ✗ "
    "(no). After ✓, run the same command again. Without that hook nothing can be chosen."
)
NO_PLAN = "No such plan. Show one with ./savia cap plan."


def flat(value):
    """One line without hidden characters: a text of others cannot pass for a line of ours."""
    return " ".join("".join(c for c in " ".join(str(value).split()) if visible(c)).split())


def to_approve(title, *rows):
    """The exact text of a yes. Every value goes through here, whoever wrote it."""
    return "\n".join([title, *(f"{label}: {flat(value)}" for label, value in rows)])


def record(pid):
    need(re.fullmatch(r"g-[0-9a-f]{8}", pid), NO_PLAN)
    return home() / PLANS / (pid + ".json")


def stored(pid):
    plan = read(record(pid), keys=("goal", "done_when", "jobs", "asks", "log"))
    need(plan, NO_PLAN)
    return plan


def awaiting():
    """What was shown and waits for the yes, for the same gate as the proposals of memory."""
    for path in private(home() / PLANS).glob("g-*.json"):
        with contextlib.suppress(Stop, KeyError, TypeError, AttributeError):
            yield from read(path, keys=("asks",))["asks"].values()


def own_state(cfg, pid):
    """The catalogue, told where the state of this plan lives. Git may not climb out of it."""
    folder = private(home() / PLANS / pid)
    folder.mkdir(mode=0o700, exist_ok=True)
    return ceiling(cfg, folder), f"--project={folder}"


def chosen(plan):
    """By job, the choices that were made."""
    done = [r for r in plan["log"] if r["what"] == "choice" and r["state"] != "unconfirmed"]
    return {r["job"]: r["method"] for r in done}


def unsettled(plan, what, job=None):
    need(
        all(
            r["state"] == "unconfirmed"
            for r in plan["log"]
            if (r["what"], r.get("job")) == (what, job)
        ),
        f"This plan already has its {what} for that. Show a new plan to decide again.",
    )


def agreed(pid, screen, row):
    """(id, None) once, when the person chose ✓ under exactly this screen; if not, (id, what to ask).
    The assistant cannot declare it: without what the hook recorded the answer is no, in any client.
    """
    from . import memory  # which uses this module

    eid = "e-" + sha(screen.encode())[:8]
    with lock():
        plan = stored(pid)
        unsettled(plan, row["what"], row.get("job"))
        note = {"text": screen, "source": "catalogue"}
        new = {"id": eid, "date": memory.instant(), "notes": [note], "retire": None}
        # Only the date is taken from the file: the gate must show the text of this very choice.
        rec = plan["asks"][eid] = {**new, "date": plan["asks"].get(eid, new)["date"]}
        ask = None
        try:
            consent.spend([(eid, memory.fingerprint(rec))])
        except Stop:
            ask = {"changed": False, "ask": {"header": eid, "question": screen}, "next": ASK}
        else:
            said = {"when": utc(), "consent": consent.CHECKED, "ask": eid, "shown": screen}
            plan["log"].append({**row, **said, "state": "started"})
        save(record(pid), plan)
    return eid, ask


def settle(pid, eid, state, said=()):
    with lock():
        plan = stored(pid)
        row = next(r for r in reversed(plan["log"]) if r.get("ask") == eid)
        row.update(state=state, **({"catalogue": list(said)} if said else {}))
        save(record(pid), plan)
    return {"changed": True, "catalogue_without_authority": list(said)}


def moved(pid, eid, cfg, *args):
    """One move, noted before and after. Whatever cuts it, the trail says that it was tried."""
    unsure = f"It may or may not have moved: see ./savia cap check {pid}"
    try:
        said = evolved(cfg, (unsure, "not confirmed. " + unsure), *args)
        need(said[0].startswith(("State ", "Noted (")), f"{said[0][:200]}. {unsure}")
    except BaseException:
        settle(pid, eid, "unconfirmed")
        raise
    return settle(pid, eid, "done", said)


def choose(pid, job, method, retired=()):
    """One candidate, or none, for one job of a plan that was shown."""
    plan = stored(pid)
    need(1 <= job <= len(plan["jobs"]), "That plan has no such job.")
    row = plan["jobs"][job - 1]
    found = next((c for c in row["candidates"] if c["id"] == method), None)
    need(found or method == NONE, "That is not a candidate of this job in this plan.")
    unsettled(plan, "choice", job)
    title, mine = f"Choose in plan {pid}", {method, *chosen(plan).values()}
    rows = [("Goal", plan["goal"]), ("Done when", plan["done_when"]), (f"Job {job}", row["job"])]
    entry = {"what": "choice", "job": job, "method": method}
    if not found:
        rows.append(("Method", "none of the catalogue"))
        # The catalogue is not asked here: a choice that was cut may have moved it.
        cut = {r["method"] for r in plan["log"] if r["state"] == "unconfirmed" and "job" in r}
        if left := sorted(cut - mine - {NONE}):
            rows.append(("May still be followed, not confirmed", ", ".join(left)))
        effect = "Savia2 notes that this job goes without one. The catalogue is not called."
        eid, ask = agreed(pid, to_approve(title, *rows, ("Effect", effect)), entry)
        return ask or settle(pid, eid, "done")
    need(method not in retired, "That method is retired here.")
    cfg = connected()
    known = cards(cfg).get(method)
    need(known, "The catalogue no longer offers that method. Show a new plan.")
    cfg, project = own_state(cfg, pid)
    options = [project, f"--done-when={plan['done_when']}", "--add", f"--job={row['job']}"]
    options += [f"--pick={method}", "--", plan["goal"]]
    trial = evolved(cfg, ("Nothing was chosen.", "nothing was chosen"), "--plan", *options)
    # Only this method may come in, besides what the person had already chosen.
    stay = {r.split()[1] for r in trial if r.startswith("= ")}
    lines = {m[2]: m[1] for r in trial if (m := SETTLED.fullmatch(r))}
    need(
        set(lines) <= mine
        and (method in lines or method in stay)
        and not any(ASKED.fullmatch(r) or r.startswith("- Stop") for r in trial),
        "The catalogue would move more than this choice. Nothing was chosen: show a new plan.",
    )
    marks = found.get("marks", [])
    if any(r.startswith("Unconfirmed source") and method in r for r in trial):
        marks = list(dict.fromkeys([*marks, MEANS["*"]]))
    effect = "the catalogue follows it for this job. Nothing is loaded or run."
    if lines.get(method, "").startswith("~"):
        effect = "it does not fit in the budget: the catalogue notes it as pending, not followed."
    rows.append(("Method", f"{method} {known['version']} · from {found['origin']}"))
    if marks:
        rows.append(("Marked", "; ".join(marks)))
    rows.append(("What it is for", found.get("description", "")))
    if left := sorted(stay - mine):
        rows.append(("Already followed there, from a choice not confirmed", ", ".join(left)))
    eid, ask = agreed(pid, to_approve(title, *rows, ("Effect", effect)), {**entry, "marks": marks})
    return ask or moved(pid, eid, cfg, *options)


def follow(pid, ident):
    """Tell the catalogue that a chosen method was read, so that its result can be counted."""
    plan = stored(pid)
    job = next((j for j, m in chosen(plan).items() if m == ident), None)
    need(job, "That method was not chosen in this plan.")
    cfg, project = own_state(connected(), pid)
    of = next(r["ask"] for r in plan["log"] if (r.get("job"), r.get("method")) == (job, ident))
    with lock():
        plan = stored(pid)
        entry = {"what": "loaded", "job": job, "method": ident, "when": utc(), "choice": of}
        plan["log"].append({**entry, "state": "started"})
        at = len(plan["log"]) - 1
        save(record(pid), plan)
    state = "unconfirmed"
    try:
        run(cfg, "load", "--brief", project, "--", ident, seconds=100)
    except (Stop, OSError, subprocess.TimeoutExpired):
        raise Stop(
            f"The catalogue may not have noted the reading: ./savia cap check {pid}"
        ) from None
    else:
        # A load says nothing when its note fails: only the check of the catalogue shows it.
        read_as = re.compile(rf"- {re.escape(ident)}(?: must leave:|: go back to|: its text has).*")
        with contextlib.suppress(Stop):
            said = evolved(cfg, ("Check by hand.", "no check"), project, "--check")
            if any(map(read_as.fullmatch, said)):
                state = "done"
    finally:
        with lock():
            plan = stored(pid)
            plan["log"][at]["state"] = state
            save(record(pid), plan)


def check(pid):
    """What the plan said would end it, and what the catalogue asks to see. It decides nothing."""
    plan = stored(pid)
    picks = chosen(plan)
    try:
        cfg, project = own_state(connected(), pid)
        said = evolved(cfg, ("Check by hand.", "no check"), project, "--check")
    except Stop as e:
        said = [str(e)]
    jobs = enumerate(plan["jobs"], 1)
    return {
        "plan": pid,
        "done_when": plan["done_when"],
        "jobs": [{"job": r["job"], "choice": picks.get(n, "not chosen")} for n, r in jobs],
        "catalogue_without_authority": said,
        "trail": plan["log"],
        "result": f"The person says it. Ask them, then ./savia cap outcome {pid} RESULT",
    }


def outcome(pid, result):
    """How it went, in the word of the person."""
    plan = stored(pid)
    said, known = RESULTS[result]
    used = sorted(set(chosen(plan).values()) - {NONE})
    unsettled(plan, "outcome")
    counted = bool(used and known)
    effect = "only Savia2 notes it. The catalogue is not called."
    if counted:
        effect = "the catalogue counts it, as seen by a person, for those that were loaded."
    screen = to_approve(
        f"Note the result of plan {pid}",
        ("Goal", plan["goal"]),
        ("Done when", plan["done_when"]),
        ("Result", said),
        ("Methods chosen", ", ".join(used) or "none"),
        ("Effect", effect),
    )
    cfg, project = own_state(connected(), pid) if counted else (None, None)
    eid, ask = agreed(pid, screen, {"what": "outcome", "result": result})
    if ask:
        return ask
    if not counted:
        return settle(pid, eid, "done")
    return moved(pid, eid, cfg, project, f"--outcome={known}", "--witness=person")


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
