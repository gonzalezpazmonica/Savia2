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
# What the person says, and what the catalogue understands. It has no word for "unused" or "partly".
RESULTS = {
    "worked": ("it worked", "ok"),
    "failed": ("it did not work", "fail"),
    "blocked": ("something around it did not let it run", "blocked"),
    "unused": ("it was not used", None),
    "partly": ("partly", None),
}
# A method with one of these is not asked about again. Any other state may be sent once more.
CLOSED = {
    "counted": "already counted in the catalogue",
    "already": "the catalogue already had a result",
    "local": "already noted in Savia2",
}
# How a catalogue from before `--of` and `blocked` refuses them. It notes nothing when it does.
OLDER = re.compile(
    r"capabilities\.py(?: evolve)?: error: "
    r"(?:unrecognized arguments: --of=|argument --outcome: invalid choice: 'blocked')"
)
TOO_OLD = "this catalogue is older and takes no such result"
NOTED = re.compile(r"Noted \(person: (?:ok|fail)\) for (.+?)\.(?= From now on|$)")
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
        # A result is closed method by method, and `outcome` looks at that before this.
        if row["what"] == "choice":
            unsettled(plan, "choice", row["job"])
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
        "result": f"The person says it. Ask them, then ./savia cap outcome {pid} RESULT, "
        "or METHOD=RESULT for each one if there are several",
    }


def said_of(pid, used, words):
    """(word, {method: result}) from what the person said. No methods: say whose result it is."""
    pairs = [w.partition("=") for w in words]
    if len(pairs) == 1 and not pairs[0][1] and (word := pairs[0][0]) in RESULTS:
        # One word for several would credit or blame methods that may not have run.
        several = len(used) > 1 and word in ("worked", "failed")
        return word, None if several else dict.fromkeys(used, word)
    said = {m: r for m, eq, r in pairs if eq and m in used and r in RESULTS}
    need(
        len(said) == len(pairs),
        f"Say one of {', '.join(RESULTS)}, or METHOD=RESULT once for each method chosen in "
        f"plan {pid}.",
    )
    return None, said


def noted(plan):
    """(what became of each method in earlier sends, whether the whole result is closed)."""
    methods, closed = {}, False
    for row in plan["log"]:
        if row["what"] != "outcome":
            continue
        if "methods" not in row:  # an earlier version: one result for the whole plan
            closed = closed or row["state"] != "unconfirmed"
            continue
        closed = closed or (not row["methods"] and row["state"] == "done")
        for method, now in row["methods"].items():
            if methods.get(method, {}).get("state") not in CLOSED:
                methods[method] = now
    return methods, closed


def takes_each(cfg, project, method):
    """Whether this catalogue takes a result for one method. Asked with a check, which moves nothing."""
    words = ("Nothing was noted.", "nothing was noted")
    try:
        evolved(cfg, words, project, "--check", f"--of={method}")
    except Stop as e:
        if OLDER.search(str(e)):
            return False
        raise
    return True


def sent(cfg, project, method, code, named):
    """(state, what the catalogue said) for the result of one method. Only its word counts one."""
    options = [project, f"--outcome={code}", "--witness=person"]
    options += [f"--of={method}"] if named else []
    try:
        answer = evolved(cfg, ("It may or may not be noted.", "not confirmed"), *options)[0]
    except Stop as e:
        why = str(e)
        if OLDER.search(why):
            return "local", why
        if "already noted" in why:
            return "already", why
        return "refused" if re.search(r"(never|was) loaded", why) else "unconfirmed", why
    if (m := NOTED.match(answer)) and method in m[1].split(", "):
        return "counted", answer
    if code == "blocked" and answer.startswith("Nothing is noted against") and method in answer:
        return "blocked", answer
    return "unconfirmed", answer[:200]


def outcome(pid, words):
    """How it went, in the word of the person: one result, or one for each method of the plan."""
    words = [words] if isinstance(words, str) else words
    plan = stored(pid)
    used = sorted(set(chosen(plan).values()) - {NONE})
    word, said = said_of(pid, used, words)
    before, closed = noted(plan)
    done = {m for m in used if before.get(m, {}).get("state") in CLOSED}
    closed = closed or bool(used) and (done >= set(used) or said is not None and done >= set(said))
    need(not closed, "This plan already has its outcome for that. Show a new plan to decide again.")
    if said is None:
        ways = " ".join(f"{m}=RESULT" for m in used)
        return {
            "changed": False,
            "next": f"Several methods: nothing was sent. Ask the person how each one went "
            f"({', '.join(RESULTS)}) and run ./savia cap outcome {pid} {ways}. "
            f"They said: {word}.",
        }
    codes = {m: RESULTS[r][1] for m, r in said.items() if m not in done and RESULTS[r][1]}
    cfg, project, older = None, None, False
    if codes:
        cfg, project = own_state(connected(), pid)
        if len(used) > 1 or "blocked" in codes.values():
            older = not takes_each(cfg, project, min(codes))
    # An older catalogue still counts the only method of a plan, which needs no name.
    send = {m: c for m, c in codes.items() if not older or (len(used) == 1 and c != "blocked")}
    read_ones = {r["method"] for r in plan["log"] if r["what"] == "loaded" and r["state"] == "done"}

    def effect(method):
        if method in done:
            state = before[method]["state"]
            return f"{CLOSED[state]}: not sent again"
        if method not in said:
            return "not said: not counted"
        text = RESULTS[said[method]][0] + ". "
        if method not in send:
            why = f" ({TOO_OLD})" if method in codes else ""
            return text + f"Catalogue: not sent{why}; noted in Savia2 only"
        if send[method] == "blocked":
            return text + "Catalogue: sent as blocked; it counts nothing against it"
        unread = "" if method in read_ones else "; Savia2 has no record that it was read"
        return text + f"Catalogue: counted as seen by a person, if it was read{unread}"

    rows = [("Goal", plan["goal"]), ("Done when", plan["done_when"])]
    rows += [("Result", RESULTS[word][0])] if word else []
    rows += [(f"Method {m}", effect(m)) for m in used] or [("Methods chosen", "none")]
    if not send:
        rows.append(("Effect", "only Savia2 notes it. The catalogue is not called."))
    else:
        rows.append(("Effect", "the catalogue gets only the lines that say so."))
    now = {
        m: {"result": r, "state": "unconfirmed" if m in send else "local"}
        for m, r in said.items()
        if m not in done
    }
    entry = {"what": "outcome", "result": word or "per method", "methods": now}
    eid, ask = agreed(pid, to_approve(f"Note the result of plan {pid}", *rows), entry)
    if ask:
        return ask
    return deliver(pid, eid, cfg, project, send, now, older, len(used) > 1)


def deliver(pid, eid, cfg, project, send, now, older, named):
    """Send one result for each method, writing down each answer before the next one."""

    def write(state):
        with lock():
            plan = stored(pid)
            row = next(r for r in reversed(plan["log"]) if r.get("ask") == eid)
            row.update(state=state, methods=now)
            save(record(pid), plan)

    said = []
    for method, code in send.items():
        state, answer = (
            ("local", "") if older and named else sent(cfg, project, method, code, named)
        )
        older = older or (state == "local")
        now[method] = {**now[method], "state": state, **({"catalogue": answer} if answer else {})}
        said += [answer] if answer else []
        write("started")
    states = {v["state"] for v in now.values()}
    failed = states & {"refused", "unconfirmed"}
    state = "done" if not failed else "partial" if states - failed else "unconfirmed"
    write(state)
    unsure = f"See ./savia cap check {pid}."
    if state == "unconfirmed":
        why = next(v["catalogue"] for v in now.values() if v["state"] in failed)
        raise Stop(f"{why} Nothing was confirmed. {unsure}")
    out = {"changed": True, "state": state, "methods": now, "catalogue_without_authority": said}
    if older:
        out["note"] = f"Noted in Savia2 only where the catalogue was not sent: {TOO_OLD}."
    if failed:
        out["next"] = (
            "Only what says counted is in the catalogue. To send the rest, run the same command "
            f"again: nothing is counted twice. {unsure}"
        )
    return out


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
