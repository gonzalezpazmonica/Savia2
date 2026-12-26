"""Public CLI. One JSON result per call. Errors never print the content of a note."""

import argparse
import subprocess
import sys

from . import catalog, jobs, memory, open_catalog, start
from . import transport as ct
from .base import VERSION, Stop, encode, lock, need, parse, stdin


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop("Invalid arguments. See " + self.prog + " --help.")


def add(parent, verb, text, fn=None):
    p = parent.add_parser(verb, help=text, description=text, allow_abbrev=False)
    if fn:
        p.set_defaults(handler=fn)
    return p


def sub(parent):
    return parent.add_subparsers(dest="action", required=True)


def limited(p, n=3, top=10):
    p.add_argument("--limit", type=int, default=n, choices=range(1, top + 1), metavar=f"1-{top}")


def note(a):
    rows = []
    if a.action == "batch":
        rows = parse(stdin(262144))
    elif a.action != "withdraw":
        rows = [{"text": stdin().decode(), "source": a.source, "date": a.date}]
    return memory.change(
        rows,
        getattr(a, "id", None),
        getattr(a, "version", None),
        getattr(a, "reason", None),
        a.reconcile,
    )


def connect(a):
    need(a.home or a.database, "Give --home, or both --scope and --database.")
    return ct.switch(a.repo, a.home, a.read_only, a.mcp, a.keys, a.scope, a.database)


def initialize(_):
    with lock():
        return ct.init(ct.configuration())


def cortex(branch):
    c = sub(add(branch, "cortex", "Search, add, correct and withdraw knowledge."))
    add(
        c,
        "status",
        "Availability, mode and capacity of the store.",
        lambda a: ct.status(ct.configuration()),
    )
    add(c, "init", "Prepare your own Cortex, or check the connected one.", initialize)
    add(c, "local", "Go back to your own space without deleting the other.", lambda a: ct.switch())
    p = add(c, "connect", "Connect an existing database and its scope. Trusted code only.", connect)
    p.add_argument("--home", help="Folder with scope.json and cortex.sqlite")
    p.add_argument("--scope", help="Path to the Cortex identity, if it is elsewhere")
    p.add_argument("--database", help="Path to the existing database, if it is elsewhere")
    p.add_argument("--repo", help="Cortex repository that will run the adapter")
    p.add_argument("--keys", help="Original CORTEX_STATE_DIR folder")
    p.add_argument(
        "--mcp",
        action="store_true",
        help="Read through the stdio MCP server of the full repository",
    )
    p.add_argument("--read-only", action="store_true", help="Block writes and backups from Savia2")
    for verb, desc in [("search", "Literal search."), ("find", "Search by relevance.")]:
        p = add(c, verb, desc, lambda a: memory.search(a.query, a.limit, a.action == "find"))
        p.add_argument("query")
        limited(p, 3, 5)
    p = add(
        c,
        "read",
        "Show a fragment, always as data.",
        lambda a: memory.view(a.id, a.start, a.length),
    )
    p.add_argument("id")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--length", type=int, default=1200)
    for verb, desc in [
        ("save", "Add the text from standard input."),
        ("batch", "Add a JSON list of up to ten notes from standard input."),
        ("correct", "Replace in one transaction. New text from standard input."),
        ("withdraw", "Withdraw a note at the version you read."),
    ]:
        p = add(c, verb, desc, note)
        if verb in ("correct", "withdraw"):
            p.add_argument("id")
            p.add_argument("--version", required=True, type=int)
            p.add_argument("--reason", required=True)
        if verb in ("save", "correct"):
            p.add_argument("--source", required=True)
            p.add_argument("--date", help="UTC instant of observation, ending in Z")
        p.add_argument(
            "--reconcile",
            action="store_true",
            help="Recover the same operation after an uncertain result",
        )
    limited(
        add(
            c,
            "history",
            "Latest Savia2 receipts in this scope.",
            lambda a: memory.history(a.limit),
        ),
        5,
    )
    add(c, "impact", "Find tasks that use a reference.", lambda a: jobs.impact(a.id)).add_argument(
        "id"
    )
    add(
        c,
        "maintenance",
        "Cross withdrawals, tasks and unconfirmed operations.",
        lambda a: jobs.maintenance(),
    )
    add(c, "backup", "Export a private local bundle, unencrypted.", lambda a: memory.backup())


def capabilities(branch):
    c = sub(add(branch, "cap", "Find, load and manage Capabilities."))
    add(c, "list", "Local cards.", lambda a: catalog.browse())
    p = add(
        c,
        "search",
        "Search local methods and the open catalogue.",
        lambda a: catalog.search(a.query, a.limit),
    )
    p.add_argument("query", help="The task, named as a specialist would, in English")
    limited(p, 5)
    p = add(
        c,
        "map",
        "Browse the open catalogue: domains, a domain, a subdomain or one Capability.",
        lambda a: {"map": open_catalog.show_map(a.where)},
    )
    p.add_argument("where", nargs="?", default="")
    p = add(
        c,
        "show",
        "Load one guide.",
        lambda a: catalog.show(a.id, a.start, a.length, a.arguments),
    )
    p.add_argument("id", help="Identifier, or a Savia command such as /sprint-status")
    p.add_argument("--arguments", default="", help="Text for a guide that takes arguments")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--length", type=int, default=12000)
    add(
        c,
        "inspect",
        "Show the guide and digest of a package.",
        lambda a: catalog.content(a.path),
    ).add_argument("path")
    p = add(
        c,
        "install",
        "Register or update a reviewed guide.",
        lambda a: catalog.edit("install", a.path, a.digest),
    )
    p.add_argument("path")
    p.add_argument("--digest", required=True)
    for verb, desc in [
        ("retire", "Stop using a Capability here, from any origin."),
        ("restore", "Allow it again at the same digest."),
    ]:
        p = add(
            c,
            verb,
            desc,
            lambda a: catalog.edit(a.action, a.id, getattr(a, "digest", None), a.reason),
        )
        p.add_argument("id")
        p.add_argument("--reason", required=True)
        if verb == "restore":
            p.add_argument("--digest", required=True)
    p = add(
        c,
        "export",
        "Copy a local guide to an external folder.",
        lambda a: catalog.export(a.id, a.destination),
    )
    p.add_argument("id")
    p.add_argument("destination")
    limited(
        add(
            c,
            "history",
            "Latest private changes.",
            lambda a: catalog.registry()["history"][-a.limit :],
        ),
        5,
    )
    p = add(
        c,
        "grade",
        "Check an answer to review-premises from standard input.",
        lambda a: catalog.grade(a.case, parse(stdin())),
    )
    p.add_argument("case", choices=["archive", "plan"])


def sources(branch):
    c = sub(add(branch, "catalog", "Connect the Open Capability Catalog."))
    add(c, "status", "Connection, edition and size.", lambda a: open_catalog.status())
    p = add(
        c,
        "connect",
        "Connect a clone and pin its client. Looks in the usual places by default.",
        lambda a: open_catalog.connect(a.repo, a.clone, a.offline),
    )
    p.add_argument("--repo", help="Path to an existing clone")
    p.add_argument("--clone", action="store_true", help="Download it to ~/open-capability-catalog")
    p.add_argument(
        "--offline",
        action="store_true",
        help="Hide Capabilities whose text has to be downloaded from other repositories",
    )
    add(
        c,
        "update",
        "Fast-forward the clone and list the tasks it affects.",
        lambda a: {**open_catalog.update(), **jobs.outdated()},
    )
    add(
        c,
        "disconnect",
        "Forget the connection. Keeps the clone.",
        lambda a: open_catalog.disconnect(),
    )


def tasks(branch):
    c = sub(add(branch, "task", "Delegate and review one deliverable with a budget."))
    p = add(
        c,
        "create",
        "Record scope, checks and references.",
        lambda a: jobs.create(
            a.capability, a.goal, a.criterion, a.source, a.input, a.minutes, a.attempts
        ),
    )
    p.add_argument("capability", help="Local or from the open catalogue")
    p.add_argument("goal")
    p.add_argument("--criterion", action="append", required=True)
    p.add_argument("--source", action="append", default=[], help="Active Cortex record")
    p.add_argument("--input", action="append", default=[], help="Authorised file")
    p.add_argument("--minutes", type=int, default=90)
    p.add_argument("--attempts", type=int, choices=[1, 2], default=1)

    def task(verb, desc, fn):
        p = add(c, verb, desc, fn)
        p.add_argument("id")
        return p

    p = task(
        "delegate",
        "Issue a bounded assignment.",
        lambda a: jobs.delegate(a.id, a.to, a.change, free=a.free),
    )
    p.add_argument("--to", default="s2-executor")
    p.add_argument("--change")
    p.add_argument(
        "--free",
        action="store_true",
        help="Leave the guide out and keep the mandate and its checks",
    )
    task(
        "package",
        "Recover the same assignment in progress.",
        lambda a: jobs.delegate(a.id, again=True),
    )
    p = task("deliver", "Record a file by digest.", lambda a: jobs.deliver(a.id, a.file))
    p.add_argument("file")
    p = task(
        "review",
        "Tie evidence to the exact file.",
        lambda a: jobs.review(a.id, a.sha, a.by, a.proof, a.failure),
    )
    p.add_argument("--sha", required=True)
    p.add_argument("--by", required=True)
    p.add_argument("--proof", required=True, action="append", help="c1=locator and result")
    p.add_argument("--failure", help="Refute with a reason instead of accepting")
    p = task("cancel", "Revoke a mandate.", lambda a: jobs.cancel(a.id, a.reason))
    p.add_argument("--reason", required=True)
    task("show", "Revalidate and show the task.", lambda a: jobs.show(a.id))
    limited(
        add(
            c, "open", "Latest pending tasks, without their data.", lambda a: jobs.pending(a.limit)
        ),
        5,
    )


def main():
    parser = Parser(
        prog="./savia",
        description="Savia2 · judgement, capabilities and memory under your direction.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=VERSION)
    root = sub(parser)
    add(root, "start", "Minimal session summary.", lambda a: start.start())
    add(root, "doctor", "Local diagnosis and requirements.", lambda a: start.doctor())
    add(root, "demo", "Isolated rehearsal with made-up data.", lambda a: start.demo())
    add(
        root,
        "compute",
        "Local dated view from JSON on standard input.",
        lambda a: catalog.compute(stdin(1048576)),
    )
    cortex(root)
    capabilities(root)
    sources(root)
    tasks(root)
    try:
        args = parser.parse_args()
        result = args.handler(args)
        sys.stdout.buffer.write(encode(result))
        if isinstance(result, dict) and (
            result.get("passed") is False or result.get("valid") is False
        ):
            return 3
        return 0
    except Stop as e:
        error = str(e)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        error = "Interrupted. If something was being written, check the history before reconciling."
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
        error = "Incompatible input or answer. Check the fields, the limits and the UTF-8 encoding."
    except OSError:
        error = "Local environment failure. Check paths, permissions, dependencies and free space."
    sys.stderr.buffer.write(encode({"error": error}))
    return 2
