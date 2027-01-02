"""What a model does not need to read: long outputs reduced, and an honest count of it."""

import json
import os
import re
import sys
import time
from uuid import uuid4

from .base import ROOT, Stop, home, line, need, private, read, save, sha, utc, write_bytes

SHOWN = 1600
KEPT = 40
MOST = 32 * 1024 * 1024
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")
TROUBLE = re.compile(
    r"error|fail|fatal|exception|traceback|panic|denied|not found|undefined|unresolved|warning:",
    re.IGNORECASE,
)
FINE = re.compile(r"\b(0|no) (errors?|failures?|failed)\b", re.IGNORECASE)


def clean(text):
    """Without colours, progress bars or empty lines at the end."""
    rows = [
        r.rsplit("\r", 1)[-1].rstrip() for r in ANSI.sub("", text).replace("\r\n", "\n").split("\n")
    ]
    while rows and not rows[-1]:
        rows.pop()
    return rows


def condense(text, limit=SHOWN):
    """(what to show, whether something was left out). What fits is never touched.

    Otherwise trouble goes first, then the end, then the start, with the number of each line.
    Neighbours that differ only in their digits count as one.
    """
    rows = clean(text)
    whole = "\n".join(rows)
    if len(whole) <= limit:
        return whole, False
    shapes = [re.sub(r"\d+", "0", r) for r in rows]
    lone = [i for i, s in enumerate(shapes) if s and (i == 0 or s != shapes[i - 1])]
    trouble = [i for i in lone if TROUBLE.search(rows[i]) and not FINE.search(rows[i])]
    last = [i for i in range(max(0, len(rows) - 3), len(rows))]
    order = [*last, *trouble[:12], *reversed(lone[-12:]), *lone[:4], *trouble[12:]]
    chosen, room = set(), limit
    for i in order:
        size = min(len(rows[i]), 240) + 8
        if i not in chosen and size <= room:
            chosen.add(i)
            room -= size
    out, before = [], -1
    for i in sorted(chosen):
        if i > before + 1:
            out.append(f"… {i - before - 1} lines")
        out.append(f"{i + 1}: {rows[i][:240]}")
        before = i
    if before < len(rows) - 1:
        out.append(f"… {len(rows) - 1 - before} lines")
    return "\n".join(out), True


def folder():
    return private(home() / "outputs")


def drop_kept():
    """A note is withdrawn or corrected. Any kept output may tell of it, in its own words or in
    what was made from them, and cut or quoted in ways that cannot be searched for: all go.
    """
    for p in folder().glob("o-*.log"):
        p.unlink(missing_ok=True)


def report(raw, limit=SHOWN):
    """The short version for the model. The whole one waits in a private file."""
    text = raw.decode("utf-8", "replace")
    shown, cut = condense(text, limit)
    out = {"output": shown}
    if cut:
        ident = store(clean(text))
        out["whole"] = {"id": ident, "lines": len(clean(text)), "bytes": len(raw)}
        out["more"] = f"./savia brief {ident} --find TEXT, or --start LINE"
    count("output", bytes=len(raw), shown=len(shown.encode()))
    return out


def store(rows):
    """Keep a whole output in the private profile and return its reference."""
    ident = "o-" + uuid4().hex[:8]
    write_bytes(folder() / (ident + ".log"), "\n".join(rows).encode())
    old = sorted(folder().glob("o-*.log"), key=lambda p: p.stat().st_mtime_ns)[:-KEPT]
    for p in old:
        p.unlink(missing_ok=True)
    return ident


OWN = re.compile(r"(?:^|[|;&(]\s*)\S*savia\s")
# What the hook leaves alone: short outputs, and commands whose purpose is to read a text.
QUIET_FROM = 6000
QUIET_SHOWN = 3000
SAME_FROM = 600
READS = re.compile(
    r"(?:^|[|;&(]\s*)(?:cat|head|tail|sed|nl|less|bat|diff|git (?:-C \S+ )?(?:diff|show))\b"
)


def seen_by(event):
    """One list per conversation. A subagent has its own, because it has read other things."""
    who = f"{event.get('session_id')}/{event.get('agent_id') or ''}"
    return folder() / f"seen-{sha(who.encode())[:16]}.json"


def lighter(event):
    """The response of Bash with less to read, or nothing if it is fine as it is."""
    response, command = event.get("tool_response"), event["tool_input"]["command"]
    if type(response) is not dict or response.get("isImage") or os.getenv("SAVIA2_BRIEF") == "off":
        return None
    if OWN.search(command):
        return None
    text = response.get("stdout") or ""
    kept = response.get("persistedOutputPath")
    if kept:
        # The client shows only the beginning of what is very long. The end and the errors matter more.
        with open(kept, "rb") as f:
            text = f.read(MOST).decode("utf-8", "replace")
    if response.get("stderr"):
        text = (text.rstrip("\n") + "\n" + response["stderr"]).lstrip("\n")
    if len(text) < SAME_FROM:
        return None
    path = seen_by(event)
    try:
        seen = read(path, {})
    except Stop:
        seen = {}
    key = sha(f"{event.get('cwd')}\0{command}\0{text}".encode())
    before = seen.get(key)
    rows = clean(text)
    if before and (folder() / (before + ".log")).is_file():
        shown = f"Same output as the last time you ran this. To read it again: {again(before)}"
    else:
        shown, cut = condense(text, QUIET_SHOWN)
        reads = READS.search(command) and not kept
        long = cut and len(text) >= QUIET_FROM and not reads
        ident = store(rows)
        save(path, dict([*seen.items(), (key, ident)][-KEPT:]))
        if not long:
            return None
        shown += (
            f"\n[{len(rows)} lines, reduced. Whole: {again(ident)} --find TEXT, or --start LINE]"
        )
    count("output", bytes=len(text.encode()), shown=len(shown.encode()))
    rest = {k: v for k, v in response.items() if not k.startswith("persistedOutput")}
    return {**rest, "stdout": shown, "stderr": ""}


def again(ident):
    return f"{ROOT / 'savia'} brief {ident}"


def hook(raw):
    """Never in the way: if anything goes wrong, the client goes on with the original output."""
    try:
        new = lighter(json.loads(raw))
    except Exception:
        return
    if new:
        said = {"hookEventName": "PostToolUse", "updatedToolOutput": new}
        print(json.dumps({"hookSpecificOutput": said}))


def forget(event):
    """After compacting or clearing, the model no longer has what it had read."""
    if event.get("source") in ("compact", "clear"):
        seen_by(event).unlink(missing_ok=True)
    limit = time.time() - DAY
    for p in folder().glob("*"):
        if p.stat().st_mtime < limit:
            p.unlink(missing_ok=True)


DAY = 86400


def piped():
    """What another command prints. Your client still decides whether that command may run."""
    need(not sys.stdin.isatty(), "Use it after a pipe: COMMAND 2>&1 | ./savia brief")
    raw = sys.stdin.buffer.read(MOST + 1)
    if len(raw) > MOST:
        # Keep the end and go on reading, so that the command is not cut.
        while chunk := sys.stdin.buffer.read(1 << 20):
            raw = (raw + chunk)[-MOST:]
    out = report(raw)
    # `; echo "exit=$?"` keeps the result of the command, which a pipe would lose.
    code = re.search(rb"(?:^|\n)exit=(\d{1,3})\s*$", raw)
    if code:
        out["passed"] = code[1] == b"0"
    return out


def look(ident, find=None, start=None):
    need(re.fullmatch(r"o-[0-9a-f]{8}", ident), "Invalid reference.")
    path = folder() / (ident + ".log")
    need(
        path.is_file(),
        "That output is no longer kept. Only the last forty are, for a day, and none from before "
        "a withdrawal or a correction.",
    )
    rows = path.read_text(encoding="utf-8").split("\n")
    picked = list(enumerate(rows, 1))
    if find is not None:
        asked = line(find, 200).casefold()
        picked = [(i, r) for i, r in picked if asked in r.casefold()]
    found = len(picked)
    picked = [(i, r) for i, r in picked if i >= (start or 1)]
    out, room = [], 4 * SHOWN
    for i, r in picked:
        row = f"{i}: {r[:400]}"
        if room < len(row):
            return {"output": "\n".join(out), "matches": found, "next": i}
        out.append(row)
        room -= len(row) + 1
    return {"output": "\n".join(out), "matches": found, "next": None}


def count(what, **more):
    """One short line per event. Never the command, its output or the intention."""
    path = private(home() / "economy.jsonl")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": utc(), "what": what, **more}) + "\n")
    path.chmod(0o600)


def economy():
    """What was solved without a model, and what was not."""
    path = private(home() / "economy.jsonl")
    rows = []
    for row in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            row = json.loads(row)
            rows.append((row["at"], row["what"], row))
        except (ValueError, KeyError, TypeError):
            continue
    uses = {}
    for _, what, row in rows:
        if what == "tool":
            uses[str(row.get("name"))] = uses.get(str(row.get("name")), 0) + 1

    def total(key):
        return sum(r[key] for _, w, r in rows if w == "output" and type(r.get(key)) is int)

    def times(kind):
        return sum(w == kind for _, w, _ in rows)

    return {
        "since": rows[0][0] if rows else None,
        "solved_by_your_tools": sum(uses.values()),
        "uses": dict(sorted(uses.items(), key=lambda kv: -kv[1])[:10]),
        "deliveries_checked_by_tools": times("checked"),
        "assignments_to_a_model": times("model"),
        "output": {"bytes": total("bytes"), "shown": total("shown")},
        "note": "Counts of this profile. Bytes, not tokens: only your client knows its consumption.",
    }
