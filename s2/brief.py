"""What a model does not need to read: long outputs reduced, and an honest count of it."""

import json
import re
import sys
from uuid import uuid4

from .base import home, line, need, private, utc, write_bytes

SHOWN = 1600
KEPT = 20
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


def report(raw, limit=SHOWN):
    """The short version for the model. The whole one waits in a private file, the last twenty."""
    text = raw.decode("utf-8", "replace")
    shown, cut = condense(text, limit)
    out = {"output": shown}
    if cut:
        ident = "o-" + uuid4().hex[:8]
        write_bytes(folder() / (ident + ".log"), "\n".join(clean(text)).encode())
        old = sorted(folder().glob("o-*.log"), key=lambda p: p.stat().st_mtime_ns)[:-KEPT]
        for p in old:
            p.unlink(missing_ok=True)
        out["whole"] = {"id": ident, "lines": len(clean(text)), "bytes": len(raw)}
        out["more"] = f"./savia brief {ident} --find TEXT, or --start LINE"
    count("output", bytes=len(raw), shown=len(shown.encode()))
    return out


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
    need(path.is_file(), "That output is no longer kept. Only the last twenty are.")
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
