"""A dome or another folder of Markdown as memory.

With a Savia Vaults server, everything goes through it and its search improves with it. Without one,
the notes are read and written as files. Savia2 only rewrites the notes it created.
"""

import json
import os
import re
import stat
import tempfile
from pathlib import Path

from . import mcp
from .base import Refused, need, sha, utc

FOLDER = "savia2"
LIMIT = 1_000_000


def ordinary(p):
    """A regular file of reasonable size. A pipe or a device would never end."""
    try:
        st = p.lstat()
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and st.st_size <= LIMIT


class Files:
    """The same three operations a dome server offers, over a folder."""

    def __init__(self, cfg):
        self.root = Path(cfg["path"])

    def __enter__(self):
        need(self.root.is_dir(), "The dome folder is missing.")
        return self

    def __exit__(self, *_):
        pass

    def place(self, path):
        p = self.root / path
        need(p.resolve().is_relative_to(self.root), "The note is outside the dome.")
        return p

    def read(self, path):
        p = self.place(path)
        if not p.is_file():
            return None
        need(ordinary(p), "The note is too large.")
        return split(p.read_text(encoding="utf-8", errors="replace"))

    def write(self, path, text):
        p = self.place(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".savia2-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
        finally:
            Path(tmp).unlink(missing_ok=True)

    def search(self, query, limit, literal):
        asked = set(re.findall(r"\w{2,}", query.casefold()))
        hits = []
        for folder, inner, files in os.walk(self.root):
            inner[:] = [d for d in inner if not d.startswith(".") and d != "node_modules"]
            for f in files:
                p = Path(folder) / f
                if p.suffix != ".md" or not ordinary(p):
                    continue
                try:
                    text = p.read_text(encoding="utf-8", errors="replace").casefold()
                except OSError:
                    continue
                if literal:
                    score = int(query.casefold() in text)
                else:
                    score = sum(w in text for w in asked)
                    score = score if 2 * score >= len(asked) else 0
                if score:
                    hits.append((-score, -p.stat().st_mtime_ns, str(p.relative_to(self.root))))
        return [h[2] for h in sorted(hits)[:limit]]


class Server:
    def __init__(self, cfg):
        keep = {k: v for k, v in os.environ.items() if k in ("HOME", "PATH", "LANG")}
        keep.update({k: v for k, v in os.environ.items() if k.startswith("SAVIA_")})
        self.session = mcp.Session(cfg["command"], Path.home(), keep, 30)
        self.where = {"vault": cfg["dome"]} if cfg.get("dome") else {}

    def __enter__(self):
        self.session.__enter__()
        return self

    def __exit__(self, *args):
        self.session.__exit__(*args)

    def call(self, tool, **arguments):
        return self.session.call(tool, {**self.where, **arguments})

    def read(self, path):
        ok, value = self.call("vault_read", path=path)
        if not ok:
            need("not found" in value.lower(), "The dome refused to read a note.")
            return None
        need(
            type(value) is dict
            and type(value.get("content")) is str
            and type(value.get("frontmatter") or {}) is dict,
            "The dome gave an unexpected answer.",
        )
        return value.get("frontmatter") or {}, value["content"]

    def write(self, path, text):
        ok, _ = self.call("vault_write", path=path, content=text, message="Savia2 memory")
        need(ok, "The dome refused to save a note.")

    def search(self, query, limit, literal):
        if not literal and self.where:
            # Hybrid search, when the server offers it and the dome is indexed.
            asked = {"queries": [query], "domes": [self.where["vault"]], "k": limit}
            ok, value = self.session.call("vault_rag", asked)
            rows = value.get("results", []) if ok and isinstance(value, dict) else []
            paths = names([h for r in rows if type(r) is dict for h in r.get("hits") or []])
            if paths:
                return list(dict.fromkeys(paths))[:limit]
        ok, value = self.call("vault_search", query=query, maxResults=limit)
        need(ok and isinstance(value, list), "The dome refused the search.")
        return names(value)


def names(hits):
    """Only names of notes inside the dome, whatever the server answers."""
    found = [h.get("path") for h in hits if type(h) is dict]
    return [p for p in found if type(p) is str and p.endswith(".md") and safe(p)]


def safe(ident):
    return not ident.startswith(("/", ".", "-")) and "\\" not in ident and ".." not in ident


def split(text):
    head, sep, body = text.partition("\n---\n")
    if not (sep and head.startswith("---\n")):
        return {}, text.strip()
    fields = {}
    for row in head.splitlines()[1:]:
        k, colon, v = row.partition(":")
        if colon and re.fullmatch(r"\w+", k):
            try:
                fields[k] = json.loads(v)
            except ValueError:
                fields[k] = v.strip()
    return fields, body.strip()


def join(fields, body):
    rows = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items()]
    return "\n".join(["---", *rows, "---", "", body, ""])


def path_of(ident):
    need(safe(ident), "Invalid reference.")
    return ident if ident.endswith(".md") else f"{FOLDER}/{ident}.md"


def ident_of(path):
    m = re.fullmatch(FOLDER + r"/(n-[0-9a-f]{32})\.md", path)
    return m[1] if m else path


def record(dome, ident):
    path = path_of(ident)
    found = dome.read(path)
    need(found is not None, "The dome has no such note.")
    fields, text = found
    gone = fields.get("withdrawn_at")
    return {
        "record_id": ident,
        "version": 2 if gone else 1,
        "source_ref": str(fields.get("source") or path),
        "observed_at": fields.get("observed_at"),
        "text": None if gone else text,
        "withdrawn_at": gone,
    }


def batch(dome, body):
    """Each note is one write. Additions go first, so an interruption never loses text."""
    out = {"observe": [], "retire": []}
    for item in body["observe"]:
        ident = "n-" + sha(item["idempotency_key"].encode())[:32]
        old = dome.read(path_of(ident))
        if old and old[0].get("withdrawn_at"):
            raise Refused("Memory · WITHDRAWN_BEFORE")
        if not old:
            title = item["text"].splitlines()[0][:120]
            fields = {"title": title, "source": item["source_ref"]}
            fields["observed_at"] = item["observed_at"]
            dome.write(path_of(ident), join(fields, item["text"]))
        row = {"record_id": ident, "version": 1, "receipt": ident, "state": "active"}
        out["observe"].append({**row, "replayed": bool(old)})
    for item in body["retire"]:
        ident = item["record_id"]
        if not re.fullmatch(r"n-[0-9a-f]{32}", ident):
            raise Refused("Savia2 did not write this note. Change it with the dome's own tools.")
        old = record(dome, ident)
        if old["text"] is not None:
            need(old["version"] == item["expected_version"], "Old version. Read it again.")
            fields = {"title": "Withdrawn", "source": old["source_ref"]}
            fields.update(observed_at=old["observed_at"], withdrawn_at=utc())
            fields["reason"] = item["reason"]
            dome.write(path_of(ident), join(fields, "This note was withdrawn."))
        row = {"record_id": ident, "version": 2, "receipt": ident, "state": "withdrawn"}
        out["retire"].append({**row, "replayed": old["text"] is None})
    return out


def invoke(cfg, op, args):
    with opened(cfg) as dome:
        if op == "status":
            dome.search("savia2", 1, True)
            return {"backup": {"state": "dome", "note": "Back it up with the dome's own tools."}}
        if op == "get":
            return [record(dome, a["record_id"]) for a in args]
        if op in ("search", "find"):
            paths = dome.search(args["query"], args["limit"] + 1, op == "search")
            hits = [
                {"record_id": ident_of(p), "version": 1, "source_ref": p, "observed_at": None}
                for p in paths
            ]
            return {"hits": hits[: args["limit"]], "truncated": len(hits) > args["limit"]}
        if op == "batch":
            return batch(dome, args)
        if op == "recall":
            return recall(dome, args)
        raise Refused("A dome is backed up with its own tools.")


def recall(dome, args):
    paths = [p for op, q in args["queries"] for p in dome.search(q, args["limit"], op == "search")]
    if all(op == "search" for op, _ in args["queries"]):
        # The start of a session trusts labels, so it only takes notes that Savia2 wrote.
        paths = [p for p in paths if ident_of(p) != p]
    rows = [record(dome, ident_of(p)) for p in list(dict.fromkeys(paths))[:20]]
    return {"records": [r for r in rows if r["text"]]}


def opened(cfg):
    return Server(cfg) if cfg.get("command") else Files(cfg)
