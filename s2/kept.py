"""Tools of your own: a small script that solved something once and solves it again for free.

The person approves it when it is kept. The copy that runs is the one that was rehearsed, by
digest. The memory holds it too, so another computer or another client can recover it, and
withdrawing that note turns the tool off.
"""

import contextlib
import json
import os
import re
import shlex
import signal
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from . import brains, brief, memory, open_catalog, projects
from . import transport as ct
from .base import (
    Damaged,
    Refused,
    Stop,
    home,
    line,
    lock,
    name,
    need,
    private,
    read,
    save,
    sha,
    utc,
)
from .recall import bare

LIMIT = 32768
SECONDS = 300
FIELDS = ("name", "does", "script", "digest", "changes", "sample", "project")
# The rest of the environment, with its secrets, stays out of the tool.
PASS = (
    "HOME PATH TMPDIR USER LOGNAME XDG_CONFIG_HOME XDG_CACHE_HOME XDG_DATA_HOME DOTNET_ROOT "
    "JAVA_HOME VIRTUAL_ENV HTTPS_PROXY https_proxy NO_PROXY no_proxy SSL_CERT_FILE SSL_CERT_DIR"
).split()


def folder(project):
    # A project cannot be called like this, because names have no underscore.
    return private(home() / "tools" / (project or "_shared"))


def table(project=None):
    """Tools you can use. Those whose note was withdrawn are not among them."""
    found = stored(project)
    states = standing(found.values())
    return {k: v for k, v in found.items() if states.get(k) != "withdrawn"}


def stored(project=None):
    """Tools kept here: those of the project and the shared ones. The project's own win."""
    found = {}
    for where in (None, project) if project else (None,):
        for p in sorted(folder(where).glob("*.json")):
            try:
                found[p.stem] = load(p)
            except Damaged:
                continue
    return found


def load(path):
    rec = read(path, keys=FIELDS)
    whole = type(rec["script"]) is str and sha(rec["script"].encode()) == rec["digest"]
    if not whole or rec["name"] != path.stem:
        raise Damaged(f"The tool {path.stem} was altered. Keep it again after reviewing it.")
    return rec


def get(ident, project):
    """A tool to run. One whose note was withdrawn is not."""
    rec = find(ident, project)
    need(standing([rec]).get(rec["name"]) != "withdrawn", off(rec))
    return rec


def find(ident, project):
    for where in (project, None) if project else (None,):
        path = folder(where) / (name(ident) + ".json")
        if path.exists():
            return load(path)
    raise Stop("No such tool here. See ./savia tool list.")


def place(project, asked=None):
    """Where a tool works: the repository you are in, the one you name or the first one."""
    here = Path(asked or Path.cwd()).expanduser().resolve()
    need(here.is_dir(), "That folder does not exist.")
    if project is None:
        return here
    repos = [Path(r) for r in projects.table()[project]["repos"]]
    if any(here.is_relative_to(r) for r in repos):
        return here
    need(not asked, "That folder does not belong to the project.")
    found = [r for r in repos if r.is_dir()]
    need(found, "The repositories of the project are not here.")
    return found[0]


def execute(rec, args, where, extra=b""):
    """(exit code, output). Same language, same time zone and same order of hashes every time."""
    env = {k: os.environ[k] for k in PASS if k in os.environ}
    env.update(LC_ALL="C.UTF-8", TZ="UTC", PYTHONHASHSEED="0", NO_COLOR="1")
    with tempfile.TemporaryDirectory(prefix="savia2-") as d:
        path = Path(d) / rec["name"]
        path.write_text(rec["script"], encoding="utf-8")
        # Through its interpreter, because the temporary folder may forbid running files.
        first = rec["script"].split("\n", 1)[0][2:].split()
        with tempfile.TemporaryFile() as out:
            done = subprocess.Popen(
                [*first, str(path), *args],
                stdin=subprocess.PIPE,
                stdout=out,
                stderr=subprocess.STDOUT,
                cwd=where,
                env=env,
                start_new_session=True,
            )
            try:
                done.communicate(extra, timeout=SECONDS)
            finally:
                # What it left running goes with it, whether it ended or not.
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(done.pid, signal.SIGKILL)
                done.wait()
            size = out.seek(0, 2)
            out.seek(max(0, size - brief.MOST))
            return done.returncode, out.read()


def state_of(where):
    """A cheap witness of whether a read-only tool wrote in the repository."""
    try:
        done = subprocess.run(
            ["git", "-C", str(where), "status", "--porcelain=v1", "-uall"],
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return sha(done.stdout) if done.returncode == 0 else None


def rehearse(rec, where):
    """Twice with the sample: a tool that answers two things to one question is not a tool."""
    before = state_of(where)
    first = execute(rec, rec["sample"], where)
    again = execute(rec, rec["sample"], where)
    need(
        first[0] == 0,
        "It fails with its sample: " + brief.condense(first[1].decode("utf-8", "replace"), 300)[0],
    )
    need(first == again, "It gave two different answers to the same sample. It is not kept.")
    need(state_of(where) == before, "It changed the repository. Keep it with --changes.")
    return sha(first[1])


def keep(ident, file, does, sample=(), shared=False, changes=False, where=None):
    project = None if shared else projects.active()
    data = Path(file).expanduser().read_bytes()
    need(len(data) <= LIMIT, "A tool takes up to 32 KB. Keep a project script in its repository.")
    script = data.decode("utf-8")
    need(
        re.match(r"#!/(usr/)?(local/)?bin/[\w./+-]+( [^\n]{1,80})?\n", script),
        "The first line must name its interpreter, such as #!/usr/bin/env python3.",
    )
    rec = {
        "name": name(ident),
        "does": line(does, 160).replace("\n", " "),
        "script": script,
        "digest": sha(script.encode()),
        "changes": bool(changes),
        "sample": [line(a, 300) for a in sample],
        "project": project,
    }
    need(len(rec["sample"]) <= 10, "Up to ten arguments in the sample.")
    return settle(rec, where)


def settle(rec, where=None):
    """Rehearse, keep here and keep in memory."""
    ident, project = rec["name"], rec["project"]
    proof = None
    if not rec["changes"]:
        proof = rehearse(rec, place(project, where))
    date = memory.instant()
    path = folder(project) / (ident + ".json")
    before = {}
    with contextlib.suppress(Damaged):
        before = read(path, {})
    # Outlives other editions kept meanwhile, so that going back to it does not send it again.
    known = confirmed(before)
    carried = {"confirmed": known} if known else {}

    def store(rec):
        with lock():
            save(path, {**rec, "proof": proof, "kept": utc(), "note": {"date": date}, **carried})
        return remember(rec, date)

    # Cortex does not take back a withdrawn text. Kept again on purpose, the note says when.
    # A silent memory cannot refuse it now, only later, so then the note says it from the start.
    again = {**rec, "again": date}
    last = before.get("note", {})
    same = {**rec, **{k: before[k] for k in ("again",) if k in before}}
    if last.get("date") and not last.get("withdrawn") and waiting(draft(same)["text"]):
        # The same edition, whose note still waits: asked word for word, the memory gets one.
        rec, date = same, last["date"]
        again = {**rec, "again": date}
    elif last.get("withdrawn"):
        rec = again
    elif not answers(rec):
        found = saved_before(rec, known)
        if found:
            # Asked again, a note the memory already confirmed would arrive as its twin.
            card, note = found
            with lock():
                save(path, {**card, "proof": proof, "kept": utc(), "note": note})
            aside = replace_waiting(card, note.get("memory"))
            return report(card, proof, "saved before, not checked now", aside)
        rec = again
    try:
        done = store(rec)
    except Refused as e:
        if "WITHDRAWN_BEFORE" not in str(e):
            raise
        rec = again
        done = store(rec)
    rows = done.get("observe")
    found = done.get("id") or (rows[0]["record_id"] if rows else None)
    where = brains.current() if brains.table()["default"] else None
    link(rec, memory=where, **({"id": found} if found else {}))
    if done.get("verified"):
        release(rec, where)
    aside = replace_waiting(rec, where)
    return report(rec, proof, "saved" if done.get("verified") else "waiting", aside)


def report(rec, proof, in_memory, aside=()):
    out = {
        "tool": rec["name"],
        "project": rec["project"],
        "digest": rec["digest"],
        "rehearsed": proof is not None,
        "in_memory": in_memory,
        "use": usage(rec),
    }
    if aside:
        out["set_aside"] = set_aside(
            "The note this one replaces never reached the memory. It", aside
        )
    return out


def set_aside(what, paths):
    files = [str(p) for p in paths]
    return (
        f"{what} is kept, with the script, in {', '.join(files)}. "
        f"To delete: {shlex.join(['rm', '--', *files])}"
    )


def digest_of(rec):
    return sha(draft(rec)["text"].encode())


def confirmed(before):
    """The last card of this tool that the memory confirmed, as far as this computer knows."""
    note = before.get("note") or {}
    with contextlib.suppress(*SILENT):
        found = note.get("id") or delivered(ct.configuration(), before, note["date"])
        if found:
            again = {k: before[k] for k in ("again",) if k in before}
            return {**again, "card": digest_of(before), "note": {**note, "id": found}}
    return before.get("confirmed")


def saved_before(rec, known):
    """The card and its note if the memory in use confirmed this very card and it was not
    withdrawn here. None otherwise.
    """
    with contextlib.suppress(*SILENT):
        note = known["note"]
        card = {**rec, **{k: known[k] for k in ("again",) if k in known}}
        where = brains.current() if brains.table()["default"] else None
        if note.get("memory") != where or known["card"] != digest_of(card):
            return None
        if not (note.get("withdrawn") or withdrawn_here(note["id"])):
            return card, note
    return None


def withdrawn_here(ident):
    """A withdrawal made on this computer leaves its receipt, even if the memory is silent now."""
    for path in (home() / "receipts").glob("*/op-*.json"):
        with contextlib.suppress(Stop, KeyError, TypeError, AttributeError):
            if any(row["record_id"] == ident for row in read(path)["receipt"]["retire"]):
                return True
    return False


def queued(project, ident):
    """The notes of a tool that wait in the outbox, each with its file."""
    for path in (home() / memory.OUTBOX).glob("*.json"):
        with contextlib.suppress(Stop, KeyError, IndexError, TypeError, AttributeError):
            entry = read(path)
            if head(entry["notes"][0]) == (project, ident):
                yield path, entry


def release(rec, where):
    """The memory confirmed the card of a script, so no other card of that script waits for it."""
    with lock():
        for path, entry in queued(rec["project"], rec["name"]):
            with contextlib.suppress(ValueError, IndexError, KeyError, TypeError):
                card = json.loads(entry["notes"][0]["text"].split("\n", 1)[1])
                if card["digest"] == rec["digest"] and entry["memory"] == where:
                    if not returned(path, entry):
                        path.unlink(missing_ok=True)


def replace_waiting(rec, where):
    """What was kept before this card and still waits is no longer wanted. Delivered later, it
    would pass for a newer edition, or bring back one that was withdrawn.
    """
    body = bare(draft(rec)["text"])
    with lock():
        old = [
            path
            for path, entry in queued(rec["project"], rec["name"])
            if entry.get("memory") == where and bare(entry["notes"][0]["text"]) != body
        ]
        return move_aside(old, ".replaced")


HEAD = re.compile(r"(\[(?:shared|project:([a-z0-9-]+))\] )?\[tool:([a-z0-9-]+)\] ([^\n]*)")


def head(note):
    """(project, name) of a note of a tool, or None. It takes a note, waiting or from the memory."""
    found = HEAD.match(note["text"])
    if not found:
        return None
    fields = note.get("fields") or note
    return (found[2] if found[1] else fields.get("project")), found[3]


def card_of(text, project=None):
    """The tool and script a note holds, or None if it is not the note of a tool."""
    found = head({"text": text, "project": project})
    if found:
        with contextlib.suppress(ValueError, IndexError, KeyError, TypeError):
            digest = json.loads(text.split("\n", 1)[1])["digest"]
            return {"project": found[0], "name": found[1], "digest": digest}
    return None


def card_in(note):
    return card_of(note["text"], (note.get("fields") or note).get("project"))


def cancel(card, where, until, new=None):
    """A note of this script was withdrawn. What waited by then to say it again must not arrive, and
    the tool it would have kept on turns off, unless the `new` note of a correction holds it.
    """
    with lock():
        old = []
        for path, entry in queued(card["project"], card["name"]):
            waits = card_in(entry["notes"][0])
            same = waits and waits["digest"] == card["digest"]
            if same and entry.get("memory") in (where, None) and entry["date"] <= until:
                old.append(path)
    if not old:
        return None
    # The tool first: cut between the two, what waits is still there to start again.
    tool = {k: card[k] for k in ("project", "name", "digest")}
    if new and card_in(new) == tool:
        link(card, memory=where, id=new["record_id"])
    else:
        link(card, withdrawn=True, since=card["since"])
    with lock():
        aside = move_aside(old, ".withdrawn")
    return set_aside("What waited to say this again", aside) if aside else None


def available(ident):
    """A tool of the catalogue in use, or None if this edition no longer offers it."""
    cfg = open_catalog.connected()
    return cfg, open_catalog.tools(cfg).get(ident)


def bring(ident, digest=None):
    """Take a tool from the catalogue. First its card; it is kept with the digest of that card."""
    cfg, card = available(name(ident))
    need(card, "The catalogue has no such tool.")
    code, expected, files = open_catalog.program(cfg, card)
    whole = card["tool"]["sha256"]
    if digest is None:
        return {
            "name": ident,
            "does": card["purpose"],
            "usage": line(card["tool"]["usage"], 300),
            "code": str(Path(cfg["repo"]) / card["path"] / card["tool"]["file"]),
            "lines": code.count("\n"),
            "next": bringing(card),
        }
    need(
        len(digest) >= DIGITS and whole.startswith(digest),
        "It is not the edition that was shown. Ask again with ./savia tool bring.",
    )
    path = folder(None) / (ident + ".json")
    old = read(path) if path.exists() else {}
    need(type(old) is not dict or not old or old.get("origin"), "You have a tool of that name.")
    need(len(code.encode()) <= LIMIT, "The tool is too large.")
    rec = {
        "name": ident,
        "does": line(card["purpose"].split(". ")[0], 300),
        "script": code,
        "digest": whole,
        "changes": False,
        "sample": card["tool"]["sample"],
        "project": None,
        "usage": line(card["tool"]["usage"], 300),
        "origin": {"id": card["id"], "version": card["version"]},
    }
    # In a copy of its sample, and against the output its author published.
    with tempfile.TemporaryDirectory(prefix="savia2-") as d:
        for relative, data in files.items():
            target = Path(d) / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        for _ in range(2):
            need(
                execute(rec, rec["sample"], d) == (0, expected),
                "It does not give the output it promises on this computer. It is not kept.",
            )
    with lock():
        save(path, {**rec, "proof": sha(expected), "kept": utc()})
    return {"tool": ident, "version": card["version"], "rehearsed": True, "use": usage(rec)}


DIGITS = 16


def bringing(card):
    return f"./savia tool bring {card['id']} --digest {card['tool']['sha256'][:DIGITS]}"


def news(rec, offered):
    """What the catalogue says now of a tool that came from it."""
    card = offered.get(rec["origin"]["id"])
    if card is None:
        return {"withdrawn": True}
    return {} if card["tool"]["sha256"] == rec["digest"] else {"newer": bringing(card)}


def offered():
    """Tools of the catalogue in use. None if there is no catalogue, or it does not answer."""
    try:
        return open_catalog.tools(open_catalog.connected()) if open_catalog.available() else None
    except (Stop, OSError, ValueError, KeyError, TypeError):
        return None


def usage(rec):
    tail = " --write" if rec["changes"] else ""
    args = rec.get("usage") or ("ARGS" if rec["sample"] else "")
    return f"./savia tool use {rec['name']}{tail}" + (f" -- {args}" if args else "")


def mark(project, ident=""):
    return memory.label("", None, project, f" [tool:{ident}").rstrip()


def notes(project, ident=None):
    """What the memory holds, newest first."""
    asked = mark(project, ident + "]" if ident else "")
    cfg = ct.configuration()
    if brains.table()["default"] is None or ct.is_new(cfg):
        return []
    queries, most = [("search", asked)], 20
    if memory.takes_fields(cfg):
        # Without a label in the text, and those saved before it had a field.
        word = f"[tool:{ident}]" if ident else "[tool:"
        queries += [("search", word, {"project": project})] if project else []
        queries, most = [*queries, ("search", word)], 50
    rows = ct.recall(cfg, queries, most)["records"]
    rows = [r for r in rows if head(r) and head(r)[0] == project]
    rows = [r for r in rows if ident in (None, head(r)[1])]
    return sorted(rows, key=lambda r: r["observed_at"] or "", reverse=True)


def answers(rec):
    try:
        notes(rec["project"], rec["name"])
    except SILENT:
        return False
    return True


def draft(rec, date=None):
    """The note of a tool. The date tells a tool kept again from the note once withdrawn."""
    fields = [k for k in (*FIELDS, "again") if k != "project" and k in rec]
    card = json.dumps({k: rec[k] for k in fields})
    text = f"{mark(rec['project'], rec['name'] + ']')} {rec['does']}\n{card}"
    return {"text": text, "source": "savia2:tool", **({"date": date} if date else {})}


def remember(rec, date):
    ident, project = rec["name"], rec["project"]
    note = draft(rec, date)
    try:
        old = notes(project, ident)
        if old and bare(old[0]["text"]) == bare(note["text"]):
            return {"verified": True, "id": old[0]["record_id"]}
        if old:
            where = brains.current() if brains.table()["default"] else None
            return memory.apply(operation(old[0], "Newer edition", memory.card(note, where)))
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired):
        pass  # the outbox takes care of it
    return memory.keep_card(note, project)


def operation(row, reason, note=None):
    """Replace or withdraw a card that was just read."""
    target = {"id": row["record_id"], "version": row["version"], "reason": reason}
    target["text"] = sha(row["text"].encode())
    return {"date": memory.instant(), "notes": [note] if note else [], "retire": target}


def vouched(entry):
    """Whether an operation needs no proposal: it saves the card of a tool that was approved with
    its script and is kept here, or withdraws a note, which has to be a card as well.
    """
    if not entry["notes"]:
        return bool(entry.get("retire"))
    with contextlib.suppress(Stop, OSError, ValueError, KeyError, IndexError, TypeError):
        (note,) = entry["notes"]
        found = card_in(note)
        here = load(folder(found["project"]) / (found["name"] + ".json"))
        # The only two fields that are not in what `tool keep` showed are dates.
        for date in (note.get("date") or entry["date"], here.get("again")):
            memory.instant(date)
        said = {k: v for k, v in note.items() if k != "date"}
        return said in (draft(here), memory.clean(draft(here)))
    return False


# What a memory can fail with while it does not answer.
SILENT = (Stop, OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.TimeoutExpired)


def delivered(cfg, rec, date):
    """The identifier in the receipt of the note, also once it has left the outbox."""
    card = draft(rec, date)
    # Saved with its label or with its fields, depending on the memory at the time.
    for form in (card, memory.clean(card)):
        note = memory.normalize([form])
        with lock():
            op = memory.key_for(cfg)([note, []])
            kept = read(home() / "receipts" / ct.space(cfg) / f"op-{op}.json", {})
        if "receipt" in kept:
            return kept["receipt"]["observe"][0]["record_id"]
    return None


def waiting(text):
    wanted = head({"text": text}), bare(text)
    for path in (home() / memory.OUTBOX).glob("*.json"):
        with contextlib.suppress(Stop, KeyError, IndexError, TypeError, AttributeError):
            note = read(path)["notes"][0]
            if (head(note), bare(note["text"])) == wanted:
                return True
    return False


def withdrawals(cfg, idents):
    """The record of each identifier, None if the memory does not have it."""
    try:
        rows = ct.records(cfg, idents)[0]
        return dict(zip(idents, rows))
    except SILENT as e:
        if not ("NOT_FOUND" in str(e) or "no such note" in str(e)):
            raise
        if len(idents) == 1:
            return {idents[0]: None}
    return {k: v for i in idents for k, v in withdrawals(cfg, [i]).items()}


def standing(recs):
    """What the memory says of the note of each tool, for those with something to say.

    Only a note known to be withdrawn turns a tool off. The catalogue rules its own tools.
    """
    out, groups = {}, {}
    for rec in recs:
        note = rec.get("note") or {}
        if rec.get("origin"):
            continue
        if note.get("withdrawn"):
            out[rec["name"]] = "withdrawn"
            continue
        try:
            where = note.get("memory") or (brains.table()["default"] and brains.current())
        except SILENT:
            out[rec["name"]] = "silent"
            continue
        groups.setdefault(where, []).append(rec)
    for where, group in groups.items():
        try:
            need(where, "No memory chosen yet.")
            with brains.using(where):
                out.update(consult(where, group))
        except SILENT:
            for rec in group:
                out[rec["name"]] = "waiting" if waiting(draft(rec)["text"]) else "silent"
    return out


def consult(where, group):
    cfg = ct.configuration()
    out, known, lost = {}, {}, []
    for rec in group:
        note = rec.get("note") or {}
        found = note.get("id") or (note.get("date") and delivered(cfg, rec, note["date"]))
        if found:
            known[rec["name"]] = found
        elif waiting(draft(rec)["text"]):
            out[rec["name"]] = "waiting"
        else:
            lost.append(rec)
    if ct.is_new(cfg):
        return {r["name"]: out.get(r["name"], "absent") for r in group}
    if lost:
        # Kept before notes were linked, or its receipt is gone: the same text is the same note.
        asked = [("search", mark(r["project"], r["name"] + "]")) for r in lost]
        if memory.takes_fields(cfg):
            asked += [("search", f"[tool:{r['name']}]") for r in lost]
        rows = ct.recall(cfg, asked, 20)["records"]
        for rec in lost:
            wanted = (rec["project"], rec["name"]), bare(draft(rec)["text"])
            same = [r["record_id"] for r in rows if (head(r), bare(r["text"])) == wanted]
            if same:
                known[rec["name"]] = same[0]
            else:
                out[rec["name"]] = "absent" if "note" in rec else "older"
    gone = withdrawals(cfg, list(dict.fromkeys(known.values()))) if known else {}
    for rec in group:
        found = known.get(rec["name"])
        if found is None:
            continue
        if gone[found] is None:
            out[rec["name"]] = "absent"
        elif gone[found]["withdrawn_at"] is not None:
            state = replaced(where, rec, gone[found]["observed_at"])
            if state:
                out[rec["name"]] = state
        elif (rec.get("note") or {}).get("id") != found:
            link(rec, memory=where, id=found)
    return out


def replaced(where, rec, since):
    """Its note, dated `since`, is gone. A later one of the same script is its note now, a later one
    of another means a newer edition, and none means it was withdrawn: a note made before, even of
    the same script, does not replace it.
    """
    rows = notes(rec["project"], rec["name"])
    later = [r for r in rows if (r["observed_at"] or "") > (since or "")]
    for row in later:
        with contextlib.suppress(ValueError, IndexError, KeyError, TypeError):
            card = json.loads(row["text"].split("\n", 1)[1])
            if (card["digest"], card["changes"]) == (rec["digest"], rec["changes"]):
                link(rec, memory=where, id=row["record_id"])
                return None
    if later:
        return "newer"
    link(rec, withdrawn=True, since=since)
    return "withdrawn"


def link(rec, **note):
    """Write down here which note is the tool's, unless the tool changed meanwhile."""
    path = folder(rec["project"]) / (rec["name"] + ".json")
    with lock():
        now = read(path, {})
        if now.get("digest") == rec["digest"]:
            save(path, {**now, "note": {**now.get("note", {}), **note}})


def off(rec):
    ident = rec["name"]
    flags = " --shared" if rec["project"] is None else ""
    flags += " --changes" if rec["changes"] else ""
    flags += "".join(" " + shlex.quote("--sample=" + a) for a in rec["sample"])
    return (
        f"The note of {ident} was withdrawn from the memory, so it does not run. Its script is "
        f"still here, in {folder(rec['project']) / (ident + '.json')}. To keep it again, save the "
        f"script shown by ./savia tool show {ident} to a file and run ./savia tool keep {ident} "
        f'FILE --does "..."{flags}. To remove it: ./savia tool drop {ident} --reason "...".'
    )


def saying(state, ident):
    """What to tell of a tool that runs although its note could not be confirmed."""
    if state == "newer":
        return f"The memory has a newer edition. Recover it: ./savia tool recover {ident}"
    return {
        "silent": "The memory did not answer, so its note was not checked. It still runs.",
        "waiting": "Its note is still waiting to reach the memory. It still runs.",
        "older": "It was kept before notes were linked and its note is not known. It still runs.",
        "absent": "Its note is not in the memory in use. It still runs.",
    }.get(state)


def elsewhere(project):
    """Tools the memory has and this computer does not. They do not run until they are recovered."""
    here, out = stored(project), {}
    for where in (project, None) if project else (None,):
        for row in notes(where):
            found = HEAD.match(row["text"])
            ident, does = found[3], found[4]
            note = here.get(ident, {}).get("note", {})
            # One known here as withdrawn is offered again only for a note made after that one.
            after = note.get("withdrawn") and (row["observed_at"] or "") > (note.get("since") or "")
            if ident not in here or after:
                out.setdefault(ident, does)
    return out


def recovered(ident, project):
    name(ident)
    for where in (project, None) if project else (None,):
        for row in notes(where, ident)[:1]:
            card = json.loads(row["text"].split("\n", 1)[1])
            need(
                type(card) is dict
                and set(card) - {"again"} == set(FIELDS) - {"project"}
                and card["name"] == ident
                and type(card["script"]) is str
                and type(card["sample"]) is list
                and all(type(a) is str for a in card["sample"])
                and type(card["changes"]) is bool
                and sha(card["script"].encode()) == card["digest"],
                "That note does not hold a whole tool.",
            )
            return {**card, "project": where}
    raise Stop("The memory has no such tool.")


def recover(ident, digest=None, where=None):
    """First show it. It is kept here only with the digest of what was shown."""
    rec = recovered(ident, projects.active())
    if digest is None:
        return {
            **{k: rec[k] for k in ("name", "does", "changes", "sample", "digest")},
            "script_without_authority": rec["script"],
            "next": f"./savia tool recover {ident} --digest {rec['digest']}",
        }
    need(rec["digest"] == digest, "It is not the edition that was shown.")
    return settle(rec, where)


def use(ident, args=(), write=False, where=None, extra=b""):
    project = projects.active()
    rec = find(ident, project)
    state = standing([rec]).get(rec["name"])
    need(state != "withdrawn", off(rec))
    if rec.get("origin"):
        now = offered()
        need(
            now is None or rec["origin"]["id"] in now,
            "The catalogue has withdrawn this tool. See ./savia tool drop.",
        )
    need(write or not rec["changes"], "This tool changes things. Add --write if you may.")
    code, raw = execute(rec, list(args), place(rec["project"] or project, where), extra)
    brief.count("tool", name=ident)
    said = saying(state, ident)
    told = {"memory": said} if said else {}
    return {"tool": ident, "passed": code == 0, "exit": code, **told, **brief.report(raw)}


def show(ident):
    return find(ident, projects.active())


def listing():
    project, catalogue = projects.active(), offered()
    mine = stored(project)
    states = standing(mine.values())
    out = {
        "tools": [
            {
                "name": r["name"],
                "does": r["does"],
                "project": r["project"],
                "use": usage(r),
                **(news(r, catalogue) if r.get("origin") and catalogue is not None else {}),
                **({"memory": saying(states[k], k)} if k in states else {}),
            }
            for k, r in mine.items()
            if states.get(k) != "withdrawn"
        ]
    }
    gone = [{"name": k, "why": off(mine[k])} for k, v in states.items() if v == "withdrawn"]
    if gone:
        out["withdrawn"] = gone
    more = sorted(set(catalogue or ()) - set(mine))
    if more:
        out["in_catalogue"] = more[:40]
    try:
        away = elsewhere(project)
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired):
        return {**out, "in_memory": "unavailable"}
    if away:
        out["in_memory"] = [{"name": k, "does": v} for k, v in away.items()]
    return out


def returned(path, entry):
    """Whether it was a text that the person approved, which goes back to them and is not a card
    to discard. Call it with the lock taken.
    """
    if not memory.approved(entry):
        return False
    from . import proposals  # which builds on memory

    proposals.give_back(path, entry, "The tool it speaks of changed before it was saved.")
    return True


def move_aside(paths, suffix):
    """Take notes out of the outbox without deleting them, so they never reach the memory."""
    aside = []
    for path in paths:
        entry = read(path)
        # Gone meanwhile, another session delivered it.
        if entry and not returned(path, entry):
            with contextlib.suppress(FileNotFoundError):
                aside.append(path.rename(path.with_suffix(suffix)))
    return aside


def drop(ident, reason):
    project = projects.active()
    line(reason, 300)
    rec = find(ident, project)
    with lock():
        (folder(rec["project"]) / (ident + ".json")).unlink()
        waiting_notes = [path for path, _ in queued(rec["project"], ident)]
        # One delivered meanwhile is withdrawn below with the others.
        aside = move_aside(waiting_notes, ".dropped")
    out = {"dropped": ident}
    if aside:
        out["set_aside"] = set_aside("What waited for the memory", aside)
    try:
        for row in notes(rec["project"], ident):
            memory.apply(operation(row, reason))
    except (Stop, OSError, ValueError, subprocess.TimeoutExpired):
        return {**out, "in_memory": "still there. Withdraw it when the memory answers."}
    return out
