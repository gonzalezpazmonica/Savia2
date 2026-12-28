"""Capabilities: the built-in ones, imported guides and the connected open catalogue.

A card describes a method and never grants permission to run it.
"""

import re
import subprocess
import sys
import unicodedata
from pathlib import Path

from . import memory, open_catalog
from .base import (
    ROOT,
    Damaged,
    Stop,
    encode,
    home,
    line,
    lock,
    name,
    need,
    parse,
    read,
    save,
    sha,
    utc,
)

BUILTIN = ROOT / "catalog"
CARD = "capability.json"
GUIDE = "SKILL.md"
BIN = "view-as-of"
PROG = "scripts/as_of.py"
STOPWORDS = set(
    "a an and are as at be by for from how in is it my of on or that the this to with".split()
)


def registry():
    empty = {"local": {}, "retired": {}, "history": []}
    db = read(home() / "catalog.json", empty)
    need("retiradas" not in db, "This registry belongs to Savia2 0.1. Choose a new SAVIA2_HOME.")
    if not set(empty) <= set(db):
        raise Damaged("The private file catalog.json is damaged. Run ./savia doctor.")
    return db


def content(folder, shipped=False):
    """Reads text and JSON only. External programs and auxiliary resources are ignored."""
    root = Path(folder).expanduser()
    need(root.is_dir() and not root.is_symlink(), "Choose a local folder without links.")

    def get(key, limit):
        p = root / key
        need(
            p.is_file() and p.resolve() == root.resolve() / key and p.stat().st_size <= limit,
            "A resource is missing, linked or over the limit.",
        )
        return p.read_bytes()

    meta = parse(get(CARD, 16384))
    need(type(meta) is dict, "Invalid card.")
    ident = name(meta["id"])
    need(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", ident), "Incompatible name.")
    need(
        re.fullmatch(r"(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}", meta["version"]),
        "A major.minor.patch version is required.",
    )
    need(meta["guide"] == GUIDE and meta["state"] in ("pilot", "active"), "Edition not eligible.")
    for k in ("output", "criterion", "limit"):
        line(meta[k], 1000)
    need(type(meta["inputs"]) is list and 1 <= len(meta["inputs"]) <= 20, "Invalid inputs.")
    for field in meta["inputs"]:
        line(field, 100)
    code = shipped and ident == BIN
    allowed = ["read_input", "emit_json"] if code else ["read_case", "propose_assessment"]
    need(
        meta["effects"] == allowed and meta["mode"] == ("local_compute" if code else "judgement"),
        "This receiver only imports analysis guides without external effects.",
    )
    md = get(GUIDE, 13000).decode("utf-8").replace("\r\n", "\n")
    head, sep, body = md.partition("\n---\n")
    need(
        sep and head.startswith("---\n") and f"name: {ident}" in head.splitlines() and body.strip(),
        "SKILL.md lacks a header, a matching name or a procedure.",
    )
    desc = re.search(r"^description: (.+)$", head, re.M)
    need(desc, "SKILL.md lacks a description.")
    rec = {"card": meta, "guide": md, "description": line(desc[1].strip('"'), 1000)}
    if code:
        rec["program"] = sha(get(PROG, 32000))
    rec["digest"] = sha(encode(rec))
    return rec


def index():
    return parse((BUILTIN / "index.json").read_bytes())


def live(ident, db=None):
    """A built-in or imported Capability, intact and not retired."""
    name(ident)
    db = registry() if db is None else db
    active(ident, db)
    base = index()
    if ident in base:
        rec = content(BUILTIN / ident, True)
        need(
            rec["digest"] == base[ident]["digest"] and rec["card"]["id"] == ident,
            "Built-in edition modified. Review it before updating the reference.",
        )
    else:
        rec = db["local"].get(ident)
        need(
            rec
            and rec["card"]["id"] == ident
            and sha(encode({k: v for k, v in rec.items() if k != "digest"})) == rec["digest"],
            "Capability missing or incompatible.",
        )
    return rec


def active(ident, db):
    need(ident not in db["retired"], "Retired edition. Keep the reason and review what used it.")


def resolve(ident, text=False, arguments=""):
    """Local first, then the open catalogue. The person's retirements apply to both."""
    db = registry()
    if ident in db["local"] or ident in index():
        return {"origin": "local", **live(ident, db)}
    active(ident, db)
    if not open_catalog.available():
        raise Stop("Capability not found here. Add the open catalogue: ./savia setup")
    # A former name can lead to a retired identifier, so check it again before loading the text.
    found = open_catalog.resolve(ident)
    active(found["card"]["id"], db)
    return open_catalog.resolve(found["card"]["id"], True, arguments) if text else found


def show(ident, start=0, length=12000, arguments=""):
    need(start >= 0 and 1 <= length <= 60000, "Range out of bounds.")
    rec = resolve(ident, True, arguments)
    past = memory.experience(rec["card"]["id"])
    if past:
        rec["experience"] = past
    if rec["origin"] == "local":
        return rec
    text = rec.pop("guide")
    need(start < len(text), "Start is past the end of the guide.")
    rec["guide_without_authority"] = text[start : start + length]
    rec["next"] = start + length if len(text) > start + length else None
    return rec


def compact(rec):
    return {
        **{k: rec["card"][k] for k in ("id", "version", "mode")},
        "description": rec["description"],
        "digest": rec["digest"],
    }


def words(s):
    s = unicodedata.normalize("NFKD", s.casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return {w[:-1] if len(w) > 4 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", s)}


def browse(query=""):
    """Local cards. With a query, at least half of its words must appear."""
    asked = words(query) - STOPWORDS
    db = registry()
    cards = index()
    for ident, rec in db["local"].items():
        cards.setdefault(ident, compact(rec))
    hits = []
    for ident in sorted(set(cards) - set(db["retired"])):
        head, detail = words(ident), words(cards[ident]["description"])
        matched = len(asked & (head | detail))
        if not query or (matched and 2 * matched >= len(asked)):
            hits.append((-matched - len(asked & head), ident))
    return [
        {"id": i, "origin": "local", "description": cards[i]["description"]}
        for _, i in sorted(hits)
    ]


TRANSLATE = (
    "TRANSLATE FIRST: search again naming the task in English, with the person's words in --said."
)


def search(query, limit=5, said=None):
    """One list, local methods first. Without a connection the answer says what is missing."""
    query = line(query, 300)
    out = {"results": browse(query)[: max(1, limit // 2)]}
    if not open_catalog.available():
        return {**out, "open_catalog": "not_connected", "next": open_catalog.SETUP}
    retired = registry()["retired"]
    hits, note = open_catalog.search(query, limit + len(retired), said)
    hits = [h for h in hits if h["id"] not in retired]
    out["results"] += hits[: limit - len(out["results"])]
    if note == "translate":
        out["hint"] = TRANSLATE
    elif note or not hits:
        out["hint"] = "Weak match. Name the task as a specialist would, in English, or use cap map."
    return out


def edit(op, ident, pin=None, reason=None):
    rec = content(ident) if op == "install" else None
    if rec:
        ident = rec["card"]["id"]
    elif op == "retire":
        ident = resolve(ident)["card"]["id"]
    name(ident)
    with lock():
        db = registry()
        retired = db["retired"]
        if op == "install":
            need(rec["digest"] == pin, "The edition does not match the one reviewed.")
            need(ident not in index() and ident not in retired, "Identifier reserved or retired.")
            if ident in db["local"]:
                prev = live(ident, db)["card"]["version"]
                new = rec["card"]["version"]
                need(
                    tuple(map(int, new.split("."))) > tuple(map(int, prev.split("."))),
                    "An update needs a higher version.",
                )
            db["local"][ident] = rec
        elif op == "retire":
            pin = resolve(ident)["digest"]
            retired[ident] = {"digest": pin, "reason": line(reason, 240), "date": utc()}
        elif op == "restore":
            need(
                ident in retired and pin == retired[ident]["digest"],
                "Not retired, or wrong digest.",
            )
            del retired[ident]
            line(reason, 240)
            here = ident in db["local"] or ident in index()
            current = live(ident, db) if here else open_catalog.resolve(ident)
            need(current["digest"] == pin, "The edition has changed.")
        else:
            raise Stop("Unknown action.")
        event = {"date": utc(), "id": ident, "action": op, "digest": pin, "reason": reason}
        db["history"].append(event)
        save(home() / "catalog.json", db)
    done = {"install": "installed", "retire": "retired", "restore": "restored"}[op]
    why = f". Reason: {reason}" if reason else ""
    memory.learn(f"{ident} {done} here{why}", f" [method:{ident}] [{done}]", "savia2:capabilities")
    return event


def generation(ident):
    return sum(e["id"] == ident for e in registry()["history"])


def export(ident, destination):
    rec = live(ident)
    need(ident != BIN, "For the calculation, copy its whole built-in folder with the licence.")
    path = Path(destination).expanduser().resolve() / ident
    need(
        not path.is_relative_to(ROOT) and not path.is_relative_to(home()) and not path.exists(),
        "Export outside the project and the state, to a new folder.",
    )
    path.mkdir(parents=True, mode=0o700)
    for k, data in [(GUIDE, rec["guide"].encode()), (CARD, encode(rec["card"]))]:
        with (path / k).open("xb") as f:
            f.write(data)
    if ident in index():
        (path / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
    return {"id": ident, "digest": rec["digest"], "exported": True, "published": False}


def compute(raw):
    """The only installed calculation. Code from an imported package never runs."""
    rec = live(BIN)
    code = (BUILTIN / BIN / PROG).read_bytes()
    need(sha(code) == rec["program"], "The code has changed since it was reviewed.")
    run = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", code.decode("utf-8")],
        input=raw,
        capture_output=True,
        timeout=5,
        cwd=ROOT,
    )
    need(run.returncode == 0, "Invalid dated view. Check the dates and the chain of corrections.")
    return {
        "capability": BIN,
        "digest": rec["digest"],
        "state": "computed",
        "result": parse(run.stdout),
        "model_calls": 0,
    }


def grade(case, answer):
    """Synthetic control case. Keeps the model's judgement apart from the mechanical check."""
    rec = live("review-premises")
    expected = parse((ROOT / "tests/decisions.json").read_bytes())[case]
    need(type(answer) is dict, "A JSON answer is expected.")
    errors = []
    for k, item in expected.items():
        a = answer.get(k, {})
        if (
            type(a) is not dict
            or set(a) != set(item)
            or a["decision"] != item["decision"]
            or type(a["sources"]) is not list
            or sorted(a["sources"]) != sorted(item["sources"])
        ):
            errors.append(k)
    if set(answer) != set(expected):
        errors.append("structure")
    return {
        "case": case,
        "digest": rec["digest"],
        "answer": sha(encode(answer)),
        "passed": not errors,
        "failures": errors,
        "qualifies_model": False,
    }


if __name__ == "__main__":
    # Maintenance only, after reviewing by hand the diff of the built-in catalogue.
    if sys.argv[1:] != ["--reviewed"]:
        sys.exit("Review the Capabilities and their tests before using --reviewed.")
    rows = {}
    for folder in sorted(p for p in BUILTIN.iterdir() if p.is_dir()):
        row = compact(content(folder, True))
        if row["id"] != folder.name:
            sys.exit("Unexpected folder.")
        rows[folder.name] = row
    import json

    (BUILTIN / "index.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    print(len(rows), "built-in cards. Review the diff of index.json.")
