"""Public CLI. One JSON result per call. Errors never print the content of a note."""

import argparse
import json
import os
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from . import (
    basis,
    brains,
    brief,
    catalog,
    components,
    consent,
    jobs,
    kept,
    memory,
    open_catalog,
    projects,
    proposals,
    setup,
    start,
    variants,
    ways,
)
from . import transport as ct
from .base import VERSION, Stop, encode, need, parse, stdin


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop("Invalid arguments. See " + self.prog + " --help.")


def add(parent, verb, text, fn=None, **more):
    p = parent.add_parser(verb, help=text, description=text, allow_abbrev=False, **more)
    if fn:
        p.set_defaults(handler=fn)
    return p


def sub(parent):
    return parent.add_subparsers(dest="action", required=True)


def limited(p, n=3, top=10):
    p.add_argument("--limit", type=int, default=n, choices=range(1, top + 1), metavar=f"1-{top}")


def note(a):
    """Save, correct and withdraw only propose. The person approves the exact text."""
    if a.action == "withdraw":
        return memory.change([], a.id, a.version, a.reason)
    row = {"text": stdin().decode(), "source": a.source, "date": a.date, "kind": a.kind}
    if a.action == "correct":
        return memory.change([row], a.id, a.version, a.reason, [noted(x) for x in a.also])
    return memory.remember([row])


def noted(given):
    """ID=VERSION of another note that a correction replaces."""
    ident, _, version = given.rpartition("=")
    need(ident and version.isdecimal(), "Give each one as ID=VERSION, with the version you read.")
    return ident, int(version)


def recalling(a):
    out = memory.recall(a.query, a.limit)
    basis.consulted(out)
    return out


def reading(a):
    out = memory.view(a.id, a.start, a.length, a.history)
    if out.get("state") == "withdrawn" and not a.history:
        cfg = ct.configuration()
        if memory.keeps_history(cfg):
            # A note that was corrected is not withdrawn: it says where it went on.
            (row,) = ct.standing(cfg, [a.id])
            if row["status"] == "replaced":
                out.update(state="replaced", now=row["current"])
    # A note that no longer stands comes without text, so it is not noted.
    row, _ = memory.get(ct.configuration(), a.id)
    basis.noted([{**row, "id": a.id}])
    return out


def ours(work):
    """Copies and recoveries, only of a memory that is not shared."""

    def handler(a):
        ct.only_ours()
        return work(a)

    return handler


def approve(a):
    """ID --digest DIGEST, as many times as proposals. A digest never serves for another one."""
    words = [w for x in a.pairs for w in (x.split("=", 1) if x.startswith("--digest=") else [x])]
    need(
        words and len(words) % 3 == 0 and all(w == "--digest" for w in words[1::3]),
        "Give each proposal with its own digest: ID --digest DIGEST.",
    )
    return variants.noting(list(zip(words[::3], words[2::3])), proposals.approve)


def attach(a):
    kinds = [a.own, a.shared, bool(a.home or a.database), bool(a.dome or a.server)]
    need(
        sum(kinds) == 1,
        "Choose one: --shared, --own, a Cortex (--home) or a dome (--dome, --server).",
    )
    if a.own or a.shared:
        return ct.attach(a.name, "own" if a.own else "shared", a.default)
    if a.dome or a.server:
        command = shlex.split(a.server) if a.server else None
        return ct.attach(
            a.name,
            "dome",
            a.default,
            a.read_only,
            path=a.dome,
            command=command,
            dome_name=a.dome_name,
        )
    return ct.attach(
        a.name,
        "cortex",
        a.default,
        a.read_only,
        directory=a.home,
        scope_file=a.scope,
        database=a.database,
        keys=a.keys,
    )


def session(part, cwd=None):
    if part == "memory":
        return ct.server(ct.configuration())
    return open_catalog.server(cwd=cwd)


def tools(a):
    """What a component offers in the edition in use, in its own words."""
    with session(a.part) as s:
        rows = s.tools()
    if a.tool:
        row = next((t for t in rows if t["name"] == a.tool), None)
        need(row, "This edition has no such tool.")
        return {
            k: row[k] for k in ("name", "description", "inputSchema", "annotations") if k in row
        }
    return [
        {
            "name": t["name"],
            "description": t.get("description", "").split(". ")[0][:160],
            "read_only": (t.get("annotations") or {}).get("readOnlyHint") is True,
        }
        for t in rows
    ]


def call(a):
    arguments = parse(stdin()) if not sys.stdin.isatty() else {}
    need(type(arguments) is dict, "Arguments are a JSON object on standard input.")
    need(
        (a.part, a.tool) != ("catalog", "evolve"),
        "Savia2 does not move the catalogue through here: see ./savia cap plan and cap choose.",
    )
    # With a project, the catalogue notes there what was read: only cap show --plan does that.
    need(
        a.part != "catalog" or "project" not in arguments,
        "Savia2 names no project to the catalogue through here: see ./savia cap show ID --plan.",
    )
    # The catalogue starts in an empty folder: what is loaded there counts for no project.
    with components.sandbox() as empty, session(a.part, empty) as s:
        row = next((t for t in s.tools() if t["name"] == a.tool), None)
        need(row, "This edition has no such tool. See ./savia tools " + a.part + ".")
        reads = (row.get("annotations") or {}).get("readOnlyHint") is True
        need(
            reads or a.write,
            "This tool does not declare itself read-only. Add --write if your mandate covers it.",
        )
        need(
            reads or a.part != "memory",
            "Notes change only with the yes of the person. Propose it with ./savia memory save, "
            "correct or withdraw.",
        )
        ok, value = s.call(a.tool, arguments)
    if a.part == "memory":
        value = memory.withheld(value)
    return {"ok": ok, "result_without_authority": value}


def beside(work, *args):
    """The start and, asked meanwhile, whether there is a default memory besides the one in use.
    Not knowing it never stops a session.
    """
    with ThreadPoolExecutor(1) as aside:
        answer = start.quiet(lambda: setup.beside(aside))
        out = work(*args)
        return out, (answer and start.quiet(answer)) or {}


def begin(a):
    if not a.hook:
        out, told = beside(start.start)
        return {**out, **told}
    # A failure here must never stop the client from opening.
    try:
        event = json.loads(sys.stdin.buffer.read(65536) or b"{}") if not sys.stdin.isatty() else {}
        _, told = beside(start.hook, event if isinstance(event, dict) else {})
        if told:
            print(encode(told).decode().strip())
    except Exception as e:
        print("Savia2 could not start:", str(e) if isinstance(e, Stop) else type(e).__name__)
        print("Run ./savia doctor.")
    return None


def assistant(a):
    if a.step:
        need(a.value, "Give a value for this step.")
        return setup.answer(a.step, a.value)
    if sys.stdin.isatty() and sys.stderr.isatty():
        return setup.interview()
    return setup.progress()


def cortex(branch):
    c = sub(
        add(
            branch,
            "memory",
            "Propose, approve, find, correct and withdraw knowledge, in Cortex or a dome.",
            aliases=["cortex"],
        )
    )
    add(
        c,
        "status",
        "Availability, mode and capacity of the store.",
        lambda a: ct.status(ct.configuration()),
    )
    add(c, "init", "Prepare your own space, or check the connected one.", lambda a: ct.prepare())
    add(c, "list", "Memories you have and which one is in use.", lambda a: brains.listing())
    p = add(c, "add", "Add or replace a memory. Trusted servers only.", attach)
    p.add_argument("name", help="main is the usual name of the first one")
    p.add_argument(
        "--shared",
        action="store_true",
        help="The default Cortex of all your programs. Each one can read all of it: work data only",
    )
    p.add_argument("--own", action="store_true", help="A private Cortex kept by Savia2")
    p.add_argument("--home", help="Cortex folder with scope.json and cortex.sqlite")
    p.add_argument("--scope", help="Path to the Cortex identity, if it is elsewhere")
    p.add_argument("--database", help="Path to the existing database, if it is elsewhere")
    p.add_argument("--keys", help="Original CORTEX_STATE_DIR folder")
    p.add_argument("--dome", help="Folder of Markdown notes")
    p.add_argument("--server", help="Command that starts the MCP server of the dome")
    p.add_argument("--dome-name", help="Which dome, if the server has several")
    p.add_argument("--read-only", action="store_true", help="Block writes and backups")
    p.add_argument("--default", action="store_true", help="Use it when a project has none")
    add(c, "use", "Choose the default memory.", lambda a: brains.use(a.name)).add_argument("name")
    add(
        c, "remove", "Forget a connection. Keeps its content.", lambda a: brains.remove(a.name)
    ).add_argument("name")
    p = add(
        c,
        "recall",
        "What is known about the project and a task.",
        recalling,
    )
    p.add_argument("query", nargs="?")
    limited(p, 5)
    add(c, "flush", "Deliver what was approved and still waits.", lambda a: memory.flush())
    for verb, desc in [("search", "Literal search."), ("find", "Search by relevance.")]:
        p = add(c, verb, desc, lambda a: memory.search(a.query, a.limit, a.action == "find"))
        p.add_argument("query")
        limited(p, 3, 5)
    p = add(
        c,
        "read",
        "Show a fragment, always as data. With --history, what the note said before.",
        reading,
    )
    p.add_argument("id")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--length", type=int, default=1200)
    p.add_argument(
        "--history",
        action="store_true",
        help="Its versions, oldest first, if the memory keeps them. Never shown without this",
    )
    for verb, desc in [
        ("save", "Propose the text from standard input. It is saved when the person approves it."),
        (
            "correct",
            "Propose to replace a note, or up to twenty by one. New text from standard input. It says "
            "whether the old text is kept as history or erased.",
        ),
        ("withdraw", "Propose to withdraw a note at the version you read."),
    ]:
        p = add(c, verb, desc, note)
        if verb in ("correct", "withdraw"):
            p.add_argument("id")
            p.add_argument("--version", required=True, type=int)
            p.add_argument("--reason", required=True)
        if verb == "correct":
            p.add_argument(
                "--also",
                action="append",
                default=[],
                metavar="ID=VERSION",
                help="Another note that the new one replaces. Repeat it. Needs a memory with history",
            )
        if verb in ("save", "correct"):
            p.add_argument("--source", required=True)
            p.add_argument("--date", help="UTC instant of observation, ending in Z")
            p.add_argument("--kind", choices=memory.KINDS)
    add(
        c,
        "batch",
        "Propose each note of a JSON list of up to ten from standard input.",
        lambda a: memory.remember(parse(stdin(262144))),
    )
    add(
        c,
        "pending",
        "What was proposed and waits for the person, with its exact text and digest.",
        lambda a: proposals.pending(),
    )
    p = add(
        c,
        "approve",
        "Save what the person approved: ID --digest DIGEST, repeated for each proposal. "
        "In Claude Code it needs the yes that the question left.",
        approve,
    )
    # argparse cannot tie each option to the word before it.
    p.add_argument("pairs", nargs=argparse.REMAINDER, metavar="ID --digest DIGEST")
    add(
        c,
        "gate",
        "For the client: note what a question showed and what the person chose.",
        lambda a: consent.gate(sys.stdin.buffer.read(1 << 24)),
    )
    p = add(c, "reject", "Discard proposals and their text.", lambda a: proposals.reject(a.id))
    p.add_argument("id", nargs="+")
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
    add(c, "backup", "Export a private local bundle, unencrypted.", ours(lambda a: memory.backup()))
    p = add(
        c,
        "restore",
        "Recover the Cortex kept by Savia2 from a copy. Sets the current files aside.",
        ours(lambda a: memory.restore(a.file)),
    )
    p.add_argument(
        "file",
        nargs="?",
        help="Name of a copy. By default, the latest. COPY:returning=ID,ID accepts that those "
        "notes may come back",
    )


def guide(a):
    out = catalog.show(a.id, a.start, a.length, a.arguments)
    if a.plan:
        open_catalog.follow(a.plan, a.id)
    return out


def capabilities(branch):
    c = sub(add(branch, "cap", "Find, load and manage Capabilities."))
    add(c, "list", "Local cards.", lambda a: catalog.browse())
    p = add(
        c,
        "search",
        "Search local methods and the open catalogue.",
        lambda a: catalog.search(a.query, a.limit, a.said),
    )
    p.add_argument("query", help="The task, named as a specialist would, in English")
    p.add_argument("--said", help="The person's own words, untranslated: together they find more")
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
        "plan",
        "Candidates of the open catalogue for one to four jobs. Activates and chooses nothing.",
        lambda a: open_catalog.plan(a.goal, a.job, a.done_when, catalog.registry()["retired"]),
    )
    p.add_argument("goal", help="What the person wants, in one sentence")
    p.add_argument(
        "--job", action="append", default=[], help='"field: job", in English. Up to four'
    )
    p.add_argument("--done-when", default="", help="Observable finish line")
    p = add(
        c,
        "choose",
        "A candidate, or none, for one job of a plan. It asks for the person's yes first; its limits are in SECURITY.md.",
        lambda a: open_catalog.choose(a.plan, a.job, a.method, catalog.registry()["retired"]),
    )
    p.add_argument("plan", help="As cap plan gave it")
    p.add_argument("job", type=int, help="Its number in the plan, from 1")
    p.add_argument("method", help="The identifier of a candidate, or none")
    p = add(
        c,
        "check",
        "The finish line of a plan and what the catalogue asks to see. It decides nothing.",
        lambda a: open_catalog.check(a.plan),
    )
    p.add_argument("plan")
    p = add(
        c,
        "outcome",
        "Note how a plan went, in the word of the person. It asks for their yes; its limits are in SECURITY.md.",
        lambda a: open_catalog.outcome(a.plan, a.result),
    )
    p.add_argument("plan")
    p.add_argument("result", choices=list(open_catalog.RESULTS))
    p = add(c, "show", "Load one guide.", guide)
    p.add_argument("id", help="Identifier, or a Savia command such as /sprint-status")
    p.add_argument("--arguments", default="", help="Text for a guide that takes arguments")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--length", type=int, default=12000)
    p.add_argument("--plan", help="It was chosen there: tell the catalogue that it was read")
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


def parts(branch):
    c = sub(add(branch, "component", "The catalogue and Cortex, which evolve outside Savia2."))
    add(c, "status", "Edition in use and last check.", lambda a: components.status())
    p = add(
        c,
        "update",
        "Rehearse the latest editions and adopt those that pass.",
        lambda a: components.update([a.name] if a.name else None),
    )
    p.add_argument("name", nargs="?", choices=list(components.SPEC))
    p = add(
        c,
        "use",
        "Choose where a component comes from. By default, editions kept by Savia2.",
        lambda a: components.use(a.name, a.repo, a.url, a.offline),
    )
    p.add_argument("name", choices=list(components.SPEC))
    p.add_argument("--repo", help="A copy of yours, which you update")
    p.add_argument("--url", help="A mirror or a fork")
    p.add_argument("--offline", action="store_true", help="catalog: hide what needs a download")
    for verb, desc, fn in [
        ("rollback", "Return to the previous edition and skip the discarded one.", "rollback"),
        ("drop", "Stop using it. Cortex returns to the built-in engine.", "drop"),
    ]:
        add(c, verb, desc, lambda a, fn=fn: getattr(components, fn)(a.name)).add_argument(
            "name", choices=list(components.SPEC)
        )
    add(
        c, "policy", "When to adopt new editions.", lambda a: components.set_policy(a.value)
    ).add_argument("value", choices=["follow", "review", "offline"])
    for verb, desc, fn in [
        ("tools", "What a component offers in this edition.", tools),
        ("call", "Call any of its tools. JSON arguments on standard input.", call),
    ]:
        p = add(branch, verb, desc, fn)
        p.add_argument("part", choices=["catalog", "memory"])
        p.add_argument("tool", nargs="?" if verb == "tools" else None)
        if verb == "call":
            p.add_argument("--write", action="store_true", help="Allow a tool that can change data")


def workspaces(branch):
    c = sub(add(branch, "project", "Repositories and memory of each project."))
    add(
        c,
        "list",
        "Your projects.",
        lambda a: {"active": projects.active(), "projects": projects.table()},
    )
    p = add(
        c,
        "add",
        "Create a project or add repositories to it.",
        lambda a: projects.add(a.name, a.repo, a.memory),
    )
    p.add_argument("name")
    p.add_argument("--repo", action="append", required=True, help="Repeat it for each one")
    p.add_argument("--memory", help="A memory of its own, kept apart from the rest")
    add(
        c, "remove", "Forget a project. Keeps its files.", lambda a: projects.remove(a.name)
    ).add_argument("name")
    p = add(
        branch,
        "open",
        "Start Claude Code with every repository of a project.",
        lambda a: projects.open_client(a.name, a.extra),
    )
    p.add_argument("name", nargs="?")
    p.add_argument("extra", nargs=argparse.REMAINDER, help="Options for the client")


def shorten(a):
    if a.hook:
        return brief.hook(sys.stdin.buffer.read(1 << 27))
    return brief.look(a.id, a.find, a.start) if a.id else brief.piped()


def first(branch):
    p = add(
        branch,
        "how",
        "The cheapest way to solve something: known, tool, program, method. No model.",
        lambda a: ways.how(a.intent, a.said, a.scope),
    )
    p.add_argument("intent", help="What you want to achieve, in English")
    p.add_argument("--said", help="The person's own words, untranslated: together they find more")
    p.add_argument(
        "--scope",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Scope of the task that INTENT names: only an approved variant of it serves. Repeat it",
    )
    p = add(
        branch,
        "brief",
        "Reduce a long output: COMMAND 2>&1 | ./savia brief. Or look inside a kept one.",
        shorten,
    )
    p.add_argument("--hook", action="store_true", help="For the client: an event on standard input")
    p.add_argument("id", nargs="?")
    p.add_argument("--find", help="Only lines with this text")
    p.add_argument("--start", type=int, help="From this line")
    add(
        branch,
        "economy",
        "What was solved without a model, and what was not.",
        lambda a: brief.economy(),
    )
    c = sub(add(branch, "tool", "Small tools of yours, rehearsed once and used for free."))
    add(c, "list", "Tools in reach, here and in memory.", lambda a: kept.listing())
    p = add(
        c,
        "keep",
        "Rehearse a script and keep it, here and in memory. The person approves it.",
        lambda a: kept.keep(a.name, a.file, a.does, a.sample, a.shared, a.changes, a.where),
    )
    p.add_argument("name")
    p.add_argument("file", help="Script whose first line names its interpreter")
    p.add_argument("--does", required=True, help="What it solves, in English and in one line")
    p.add_argument("--shared", action="store_true", help="For every project")
    p.add_argument(
        "--changes",
        action="store_true",
        help="It writes or sends something. It is not rehearsed, and each use needs --write",
    )
    p.add_argument(
        "--sample",
        action="append",
        default=[],
        help="Argument for the rehearsal. Repeat it, as --sample=VALUE",
    )
    p.add_argument("--where", help="Repository to work in")
    p = add(
        c,
        "use",
        "Run a kept tool. Its arguments go after --.",
        lambda a: kept.use(
            a.name,
            a.args,
            a.write,
            a.where,
            stdin(1 << 24) if a.input else b"",
        ),
    )
    p.add_argument("name")
    p.add_argument("--write", action="store_true", help="Allow a tool that changes things")
    p.add_argument("--where", help="Repository to work in")
    p.add_argument("--input", action="store_true", help="Pass it the standard input")
    p.add_argument("args", nargs="*", help="Always after --")
    add(c, "show", "Its script and its card.", lambda a: kept.show(a.name)).add_argument("name")
    p = add(
        c,
        "recover",
        "Show a tool of the memory. With its digest, rehearse it and keep it here.",
        lambda a: kept.recover(a.name, a.digest, a.where),
    )
    p.add_argument("name")
    p.add_argument("--digest")
    p.add_argument("--where", help="Repository to work in")
    p = add(
        c,
        "bring",
        "Show a tool of the catalogue. With its digest, rehearse it and keep it for every project.",
        lambda a: kept.bring(a.name, a.digest),
    )
    p.add_argument("name")
    p.add_argument("--digest")
    p = add(c, "drop", "Forget a tool, here and in memory.", lambda a: kept.drop(a.name, a.reason))
    p.add_argument("name")
    p.add_argument("--reason", required=True)


def variant(branch):
    c = sub(add(branch, "variant", "Which kept tool, with which settings, serves a scope."))

    def scoped(p):
        p.add_argument("task", help="Name of the task, such as sort-parts")
        p.add_argument(
            "--scope",
            action="append",
            required=True,
            metavar="KEY=VALUE",
            help="Repeat it: the scope has to be the same, key by key",
        )
        return p

    p = scoped(
        add(
            c,
            "propose",
            "Propose a variant. It is used once the person approves it.",
            lambda a: variants.propose(
                a.task,
                variants.pairs(a.scope),
                a.tool,
                variants.pairs(a.set, "setting"),
                a.evidence,
                a.invalid_if,
                a.source,
                a.from_note,
                a.shared,
            ),
        )
    )
    p.add_argument("--tool", required=True, help="A kept tool, at the edition it has now")
    p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    p.add_argument("--evidence", action="append", default=[], help="Opaque reference. Repeat it")
    p.add_argument("--invalid-if", required=True, help="What would make it wrong")
    p.add_argument("--source", required=True)
    p.add_argument("--from", dest="from_note", help="Note it rests on: withdrawn, so is this")
    p.add_argument("--shared", action="store_true", help="For every project")
    p = scoped(
        add(
            c,
            "run",
            "Choose, check and run the variant of a scope. Its arguments go after --.",
            lambda a: variants.run(
                a.task,
                variants.pairs(a.scope),
                a.args,
                stdin(1 << 24) if a.input else b"",
            ),
        )
    )
    p.add_argument("--input", action="store_true", help="Pass it the standard input")
    p.add_argument("args", nargs="*", help="Always after --")


def tasks(branch):
    c = sub(add(branch, "task", "Delegate and review one deliverable with a budget."))
    add(
        c,
        "gate",
        "For the client: an agent of Savia2 only starts with its assignment.",
        lambda a: jobs.gate(sys.stdin.buffer.read(1 << 24)),
    )
    p = add(
        c,
        "create",
        "Record scope, checks and references.",
        lambda a: jobs.create(
            a.capability,
            a.goal,
            a.criterion,
            a.source,
            a.input,
            a.minutes,
            a.attempts,
            a.check,
            a.because,
            a.variant,
            variants.pairs(a.scope) or None,
            a.decided_by,
            a.affects,
        ),
    )
    p.add_argument("capability", help="Local or from the open catalogue")
    p.add_argument("goal")
    p.add_argument("--criterion", action="append", required=True)
    p.add_argument("--source", action="append", default=[], help="Active Cortex record")
    p.add_argument("--input", action="append", default=[], help="Authorised file")
    p.add_argument(
        "--check", action="append", default=[], help="c1=TOOL of yours that decides a criterion"
    )
    p.add_argument("--because", help="Why a tool in reach is not enough")
    p.add_argument("--variant", help="Variant it works with: checked now and at each step")
    p.add_argument(
        "--scope",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Scope of the task, required with --variant and the same as its own. Repeat it",
    )
    p.add_argument(
        "--decided-by",
        action="append",
        default=[],
        metavar="REF",
        help="A criterion read from memory that decided the choice, as the preview names it, or none",
    )
    p.add_argument(
        "--affects",
        action="append",
        default=[],
        metavar="ID",
        help="Someone the result affects, as an opaque identifier. Repeat it",
    )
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


def grammar():
    """Every public command, with its options. The tests take their inventory from here."""
    parser = Parser(
        prog="./savia",
        description="Savia2 · judgement, capabilities and memory under your direction.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=VERSION)
    root = sub(parser)
    parser.add_argument("--project", help="Work as this project, wherever you are")
    p = add(root, "setup", "Finish or repair the configuration.", assistant)
    p.add_argument("step", nargs="?", choices=["memory", "evolution", "project"])
    p.add_argument("value", nargs="?")
    p = add(root, "start", "What a session needs to know.", begin)
    p.add_argument("--hook", action="store_true", help="Text for the start of a client session")
    add(root, "doctor", "Local diagnosis and requirements.", lambda a: start.doctor())
    add(root, "demo", "Isolated rehearsal with made-up data.", lambda a: start.demo())
    add(
        root,
        "compute",
        "Local dated view from JSON on standard input.",
        lambda a: catalog.compute(stdin(1048576)),
    )
    first(root)
    cortex(root)
    capabilities(root)
    parts(root)
    workspaces(root)
    tasks(root)
    variant(root)
    return parser


def main():
    parser = grammar()
    try:
        # A person who types just ./savia gets the assistant, or the state if there is nothing left.
        given, tail = sys.argv[1:], []
        if "--" in given and {"tool", "variant"} & set(given[: given.index("--")]):
            # What follows belongs to the tool, even if it looks like an option of Savia2.
            cut = given.index("--")
            given, tail = given[:cut], given[cut + 1 :]
        args = parser.parse_args(given or (["setup"] if setup.pending() else ["start"]))
        if tail:
            need(args.action in ("use", "run"), "Only tool use and variant run take them after --.")
            args.args += tail
        if args.project:
            os.environ["SAVIA2_PROJECT"] = args.project
        result = args.handler(args)
        if result is None:
            return 0
        sys.stdout.buffer.write(encode(result))
        if isinstance(result, dict) and (
            False in (result.get(k) for k in ("passed", "valid", "verified", "created"))
        ):
            return 3
        return 0
    except Stop as e:
        error = str(e)
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        error = "Interrupted. If something was being written, check the history before reconciling."
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
        error = "Incompatible input or answer. Check the fields, the limits and the UTF-8 encoding."
    except (AttributeError, ArithmeticError, UnicodeError) as e:
        error = f"Unexpected data ({type(e).__name__}). Run ./savia doctor."
    except OSError:
        error = "Local environment failure. Check paths, permissions, dependencies and free space."
    sys.stderr.buffer.write(encode({"error": error}))
    return 2
