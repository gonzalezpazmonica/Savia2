"""Components that evolve outside Savia2: the open catalogue and the Cortex engine.

Savia2 depends on what a component does, never on its version. Each new edition is rehearsed in
isolation against that contract. If it passes it is adopted, and the previous one stays at hand. If it
fails, the working edition stays and the reason is reported.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .base import ROOT, VERSION, Stop, encode, home, need, private, read, save, sha, utc

SPEC = {
    "catalog": {
        "url": "https://github.com/gonzalezpazmonica/open-capability-catalog",
        "code": ("tools/**/*",),
        "sign": "tools/capabilities.py",
    },
    "cortex": {
        "url": "https://github.com/gonzalezpazmonica/savia-cortex",
        "code": ("src/**/*", "package.json", "package-lock.json"),
        "sign": "src/store.ts",
    },
}
BUILTIN = ROOT / "vendor" / "cortex"
EVERY = 24 * 3600


def state():
    empty = {"policy": None, "in_use": {}, "news": []}
    return read(home() / "components.json", empty, keys=empty)


def update_state(change):
    """Its own lock: components are also checked while a memory operation holds the main one."""
    with locked("components"):
        data = state()
        change(data)
        save(home() / "components.json", data)
        return data


@contextmanager
def locked(name, wait=True):
    import fcntl

    d = home()
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    with private(d / f".{name}.lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise Stop("Another update is in progress.") from None
        yield


# What 0.3.1 and earlier looked at. Only to recognise the editions they left in use.
BEFORE_032 = {
    "catalog": ("tools/*.py",),
    "cortex": ("src/*.ts", "src/stopwords/*.txt", "package.json", "package-lock.json"),
}


def pin(name, repo, patterns=None):
    """Digest of every file next to the code that can run, so that nothing can be slipped in."""
    found = {p for pattern in patterns or SPEC[name]["code"] for p in repo.glob(pattern)}
    files = sorted(p for p in found if not p.is_dir() and "__pycache__" not in p.parts)
    need(files and (repo / SPEC[name]["sign"]).is_file(), f"This is not a copy of {name}.")
    need(all(p.resolve().is_relative_to(repo) for p in files), f"Links leave the copy of {name}.")
    return sha(encode([(str(p.relative_to(repo)), sha(p.read_bytes())) for p in files]))


def policy():
    return os.environ.get("SAVIA2_POLICY") or state()["policy"] or "review"


def ready(name):
    """The edition in use, intact. A copy of yours that has changed is rehearsed again."""
    entry = state()["in_use"].get(name)
    if entry is None:
        return None
    repo = Path(entry["path"])
    need(repo.is_dir(), f"The edition of {name} is missing. Run ./savia component update {name}.")
    digest = pin(name, repo)
    if not entry.get("whole") and entry["pin"] == pin(name, repo, BEFORE_032[name]):
        clean = entry["source"] == "path" or git("-C", repo, "status", "--porcelain") == ""
        if clean:
            update_state(lambda d: d["in_use"][name].update(pin=digest, whole=True))
            entry = {**entry, "pin": digest}
    if digest != entry["pin"]:
        need(
            entry["source"] == "path",
            f"The adopted edition of {name} was altered. Run ./savia component update {name}.",
        )
        need(
            policy() == "follow",
            f"Your copy of {name} has changed. Review it and run ./savia component use {name} "
            f"--repo {repo}.",
        )
        entry = adopt(name, repo, entry)
    return entry


def rehearse(name, repo):
    from . import contracts

    try:
        return contracts.CHECK[name](repo)
    except Stop as e:
        why = str(e)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired) as e:
        why = f"unexpected answer ({type(e).__name__})"
    raise Stop(f"This edition of {name} does not meet the contract: {why}")


def adopt(name, repo, entry):
    """Rehearse and switch in one step. Nothing changes if the rehearsal fails."""
    digest = pin(name, repo)
    traits = rehearse(name, repo)
    left = None
    if name == "cortex":
        old = state()["in_use"].get(name)
        # A copy of yours changes in place, so its former code is no longer there to export.
        same = old and old["path"] == str(repo)
        writer = repo if same else Path(old["path"]) if old else BUILTIN
        left = copies(writer, {"repo": str(repo), "where": traits.get("where")}, old)
    new = {
        **{k: entry.get(k) for k in ("source", "url", "offline")},
        "path": str(repo),
        "pin": digest,
        "whole": True,
        "commit": git("-C", repo, "rev-parse", "HEAD") if (repo / ".git").exists() else None,
        "checked": time.time(),
        **traits,
        **({"not_copied": left} if left else {}),
    }

    def change(data):
        if left:
            row = {"component": name, "not_copied": left, "date": utc()}
            data["news"] = [*data["news"], row][-6:]
        before = data["in_use"].get(name)
        # Content can improve without a change of code, so the commit counts too.
        moved = before and (before["pin"], before["commit"]) != (digest, new["commit"])
        if moved and before["source"] == new["source"]:
            gained = sorted(set(new["tools"]) - set(before["tools"]))
            news = {"component": name, "from": short(before), "to": short(new), "date": utc()}
            data["news"] = [*data["news"], {**news, **({"new_tools": gained} if gained else {})}][
                -6:
            ]
            if before["path"] != new["path"]:
                new["previous"] = {k: v for k, v in before.items() if k != "previous"}
        elif before:
            new["previous"] = before.get("previous")
        data["in_use"][name] = new

    return update_state(change)["in_use"][name]


def short(entry):
    return (entry.get("commit") or entry["pin"])[:8]


# Longer than any Git step is allowed to take, so its owner is gone.
STALE = 900
GIT_CONTEXT = (
    "GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_COMMON_DIR GIT_NAMESPACE "
    "GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_EXTERNAL_DIFF"
).split()


def address(url):
    """Only encrypted or local sources: what comes from there is code that will run."""
    need(
        type(url) is str
        and url.isprintable()
        and re.fullmatch(r"(https://|ssh://|file:///|[\w.]+@[\w.-]+:)[^\s-].*", url),
        "Use an https, ssh or local file address.",
    )
    return url


def git(*args, seconds=600):
    exe = shutil.which("git")
    need(exe, "Git is required for this step.")
    # Variables of a surrounding Git command, such as a hook, would point to another repository.
    env = {k: v for k, v in os.environ.items() if k not in GIT_CONTEXT}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https:ssh:file")
    done = subprocess.run(
        [exe, "-c", "core.hooksPath=/dev/null", *map(str, args)],
        capture_output=True,
        text=True,
        timeout=seconds,
        env=env,
    )
    return done.stdout.strip() if done.returncode == 0 else None


def use(name, repo=None, url=None, offline=False):
    """Choose where a component comes from: a copy of yours, or editions kept by Savia2."""
    if repo:
        root = Path(repo).expanduser().resolve()
        adopt(name, root, {"source": "path", "offline": offline})
        return status()
    return update([name], url=url, offline=offline)


def drop(name):
    """Stop using a component. Cortex returns to the built-in engine, if it understands your data."""
    if name == "cortex" and state()["in_use"].get(name):
        rehearse(name, BUILTIN)
        # The built-in engine does not say where the default memory is: the one in use may.
        left = copies(BUILTIN, state()["in_use"][name])
    else:
        left = None
    update_state(lambda d: d["in_use"].pop(name, None))
    out = status()
    if left:
        out[name]["not_copied"] = left
    return out


def copies(repo, *editions):
    """Copy the memories before another engine opens them, except the default one of all the
    programs of the person and any that could be it. Returns the line that says which and why.
    """
    from . import brains, memory
    from . import transport as ct

    asked = [
        {"repo": e.get("repo") or e["path"], "where": True}
        for e in editions
        if e and e.get("where")
    ]
    verdicts, shared, unknown = {}, [], []
    for name in brains.table()["brains"]:
        entry = brains.entry(name)
        if entry["kind"] != "cortex":
            continue
        found = ct.is_default(entry, *asked)
        verdicts[name] = found is not False
        if found is not False and not entry["read_only"]:
            (unknown if found is None else shared).append(name)
    with ct.decided(verdicts):
        memory.safety_copies(repo)
    said = []
    if shared:
        said.append(
            f"Not copied: {', '.join(shared)}, the default memory of all your programs; "
            "use `cortex export --default`."
        )
    if unknown:
        said.append(
            f"Not copied: {', '.join(unknown)}, as no edition here can tell whether it is the "
            "default memory of all your programs; if it is yours alone, copy it with Cortex."
        )
    return " ".join(said) or None


def set_policy(value):
    update_state(lambda d: d.update(policy=value))
    return status()


def update(names=None, url=None, offline=None):
    """Bring the latest edition of managed components. Each one succeeds or fails on its own."""
    report = {}
    with locked("update", wait=False):
        for name in names or list(state()["in_use"]):
            entry = state()["in_use"].get(name) or {}
            try:
                report[name] = bring(name, entry, url, offline, bool(names))
            except (Stop, OSError, subprocess.TimeoutExpired) as e:
                why = str(e) if isinstance(e, Stop) else "Local failure or timeout."
                report[name] = {"updated": False, "reason": why}
    return report


def bring(name, entry, url, offline, insist):
    if entry.get("source") == "path" and not url and offline is None:
        ready(name)
        return {"updated": False, "edition": short(state()["in_use"][name]), "source": "path"}
    chosen = bool(url) or offline is not None
    url = address(url or entry.get("url") or SPEC[name]["url"])
    offline = entry.get("offline", False) if offline is None else offline
    row = git("ls-remote", "--", url, "HEAD", seconds=60)
    need(row, "The source did not answer. The edition in use stays.")
    commit = row.split()[0]
    need(re.fullmatch(r"[0-9a-f]{40,64}", commit), "The source gave an unexpected answer.")
    base = private(home() / "components" / name)
    target, store = base / commit[:12], base / "repo"
    same = entry.get("source") == "managed" and entry.get("commit") == commit
    same = same and entry.get("offline", False) == offline
    whole = target.is_dir() and git("-C", target, "diff", "--quiet", "HEAD") is not None
    if same and whole and pin(name, target) == entry["pin"]:
        update_state(lambda d: d["in_use"][name].update(checked=time.time(), url=url))
        return {"updated": False, "edition": commit[:8]}
    # Naming a source again is a new decision; until then a discarded edition stays out.
    if commit in entry.get("held", []) and not chosen:
        return {"updated": False, "edition": short(entry), "held": commit[:8]}
    failed = entry.get("rejected") or {}
    if (failed.get("commit"), failed.get("savia2")) == (commit[:8], VERSION) and not insist:
        return {"updated": False, "edition": short(entry), "reason": failed["reason"]}
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.exists():
        git("-C", store, "worktree", "remove", "--force", target)
        shutil.rmtree(target, ignore_errors=True)
    if not store.exists():
        need(git("init", "-q", "--bare", store) is not None, "Git could not prepare the folder.")
    unblock(store)
    fetched = git("-C", store, "fetch", "-q", "--depth", "1", "--", url, commit)
    cut = fetched is None and any(store.glob("*.lock"))
    need(not cut, "An earlier download was cut. Try again in 15 minutes. The edition in use stays.")
    need(fetched is not None, "The download failed. The edition in use stays.")
    git("-C", store, "worktree", "prune")
    added = git("-C", store, "worktree", "add", "-q", "--detach", target, commit)
    need(added is not None, "The edition could not be unpacked.")
    if name == "cortex":
        dependencies(target)
    try:
        new = adopt(name, target, {"source": "managed", "url": url, "offline": offline})
    except Stop as e:
        reason = str(e)

        def reject(data):
            if name in data["in_use"]:
                data["in_use"][name].update(
                    rejected={"commit": commit[:8], "reason": reason, "savia2": VERSION}
                )
                data["in_use"][name]["checked"] = time.time()

        update_state(reject)
        raise
    finally:
        tidy(name, base, store)
    out = {"updated": True, "edition": short(new), "tools": len(new["tools"])}
    return {**out, **({"not_copied": new["not_copied"]} if new.get("not_copied") else {})}


def unblock(store):
    """Git leaves its locks behind when it is cut, and then refuses every later download."""
    for p in store.rglob("*.lock"):
        if time.time() - p.stat().st_mtime > STALE:
            p.unlink(missing_ok=True)


def dependencies(target):
    """Only the MCP server needs them. Without npm, memory works and its extra tools do not."""
    npm = shutil.which("npm")
    if npm:
        cmd = [npm, "ci", "--omit=dev", "--ignore-scripts", "--silent", "--no-audit", "--no-fund"]
        try:
            subprocess.run(cmd, cwd=target, capture_output=True, timeout=300)
        except subprocess.TimeoutExpired:
            pass


def tidy(name, base, store):
    entry = state()["in_use"].get(name) or {}
    keep = {entry.get("path"), (entry.get("previous") or {}).get("path"), str(store)}
    for p in base.iterdir():
        if str(p) not in keep:
            git("-C", store, "worktree", "remove", "--force", p)
            shutil.rmtree(p, ignore_errors=True)
    git("-C", store, "worktree", "prune")


def rollback(name):
    """Return to the previous edition and do not take the discarded one again."""
    entry = state()["in_use"].get(name) or {}
    old = entry.get("previous")
    need(old and Path(old["path"]).is_dir(), "There is no previous edition to return to.")
    adopt(name, Path(old["path"]), {**old, "url": entry.get("url")})

    def hold(data):
        held = [*entry.get("held", []), *([entry["commit"]] if entry.get("commit") else [])]
        data["in_use"][name].update(held=held[-10:], previous=None)

    update_state(hold)
    return status()


def due():
    data = state()
    if (os.environ.get("SAVIA2_POLICY") or data["policy"]) != "follow":
        return False
    managed = [e for e in data["in_use"].values() if e["source"] == "managed"]
    return any(time.time() - e.get("checked", 0) > EVERY for e in managed)


def update_later():
    """One short process that outlives this command. The session never waits for the network."""
    if not due():
        return False
    subprocess.Popen(
        [sys.executable, "-B", str(ROOT / "savia"), "component", "update"],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    # Do not start another one on every command if the network is down.
    managed = [n for n, e in state()["in_use"].items() if e["source"] == "managed"]
    later = time.time() - EVERY + 3600
    update_state(lambda d: [d["in_use"][n].update(checked=later) for n in managed])
    return True


def refused():
    return {n: e["rejected"] for n, e in state()["in_use"].items() if e.get("rejected")}


def news():
    """What was adopted since the last session. Shown once."""
    rows = state()["news"]
    if rows:
        update_state(lambda d: d.update(news=[]))
    return [{k: v for k, v in r.items() if k != "date"} for r in rows]


def status():
    data = state()
    out = {"policy": data["policy"] or "undecided"}
    for name in SPEC:
        entry = data["in_use"].get(name)
        if entry is None:
            out[name] = {"source": "builtin" if name == "cortex" else "none"}
            continue
        seen = datetime.fromtimestamp(entry["checked"], timezone.utc).isoformat(timespec="minutes")
        out[name] = {"source": entry["source"], "edition": short(entry), "checked": seen}
        for k in ("rejected", "offline", "not_copied"):
            if entry.get(k):
                out[name][k] = entry[k]
        if entry.get("previous"):
            out[name]["previous"] = short(entry["previous"])
    return out


@contextmanager
def sandbox():
    with tempfile.TemporaryDirectory(prefix="savia2-contract-") as d:
        yield Path(d).resolve()
