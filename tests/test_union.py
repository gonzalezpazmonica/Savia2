"""Context, variants, bound criteria and constraints together, through the public commands.

Every person, note and date is invented. One choice uses all of them at once. Then each note in turn
is withdrawn and every way out that tells of notes or tasks is walked: none may say its words.
"""

import argparse
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import test_upgrade
from test_fields import EDITION
from test_memory import needs_node
from test_public_read import needs_public
from test_savia import HANG, Fresh, must

from s2 import cli, components, kept, projects, recall, setup, variants
from s2 import jobs as j
from s2 import memory as mem
from s2 import transport as ct
from s2.base import ROOT, encode, parse

TOOL = '#!/bin/sh\necho "chosen $*"\n'
SCOPE = ["--scope", "origin=north", "--scope", "format=v1"]
GOAL = "Choose one lamp offer, zebrapreference in mind"
DRAFT = "The first offer.\n"
METHOD = "meeting-agreements"
# The words of each note, and what else may be made from them.
MARKS = {
    "preference": ("zebrapreference",),
    "fact": ("zebrafact",),
    "constraint": ("zebraimpediment",),
    "variant": ("zebraevidence", "zebrasetting", "Zebrainvalid"),
}
WORDS = "lamp offer offline calls evening week"
# The ways out that the first version of this test walked: they alone have to tell each mark before
# the withdrawal, so that a proposal or a kept output cannot stand in for them.
FIRST = ("start", "how", "variant run", "recall", "read of", "history of the lesson", "pending")
FIRST += ("maintenance", "method", "open tasks", "new task", "impact of", "show of", "delegate")
FIRST += ("deliver", "review")
# Refusals that any memory gives: the walk asks for something that does not apply.
REFUSED = {
    "bring of nothing": "no open catalogue",
    "new task": "a tool may do it and no reason is given",
    "deliver": "the story already delivered it",
    "correct also": "one note at a time without history",
    "reconcile the stale correction": "its note was withdrawn",
}

# What every read tool of the memory's own server is asked in the walk. A tool that the edition
# offers and is not here fails the test of that edition.
CALLS = {
    "cortex_status": lambda x: {},
    "cortex_search": lambda x: {"query": "lamp", "limit": 5},
    "cortex_find": lambda x: {"query": WORDS, "limit": 5},
    "cortex_get": lambda x: {"record_id": x["lesson"]},
    "cortex_history": lambda x: {"record_id": x["lesson"]},
    "cortex_usable": lambda x: {"record_id": x["lesson"], "expected_version": 1},
    "cortex_context": lambda x: {"intent": WORDS},
    "cortex_explain": lambda x: {"claim_id": x["claim"]},
}


def walks(x, after=False):
    """(label, arguments, standard input) of each public command that can tell of notes or tasks.

    `x` holds what the story made. The inventory is taken from these lines and from the lists below.
    """
    held, digest = x["held"], x["digest"]
    listed = [
        ("start", ("start",)),
        ("start for a client", ("start", "--hook")),
        ("start of a project", ("--project", "lamps", "start")),
        ("doctor", ("doctor",)),
        ("setup", ("setup",)),
        ("economy", ("economy",)),
        ("how", ("how", WORDS, "--said", WORDS)),
        ("how with its scope", ("how", "sort lamps", *SCOPE)),
        ("backup", ("memory", "backup")),
        # Before the restore, which keeps no claim.
        *((f"call of {tool}", ("call", "memory", tool, "--write")) for tool in CALLS),
        ("restore", ("memory", "restore", x["copy"])),
        ("variant run", ("variant", "run", "sort-lamps", *SCOPE, "--", "x")),
        ("variant run of input", ("variant", "run", "sort-lamps", *SCOPE, "--input", "--", "x")),
        (
            "variant propose",
            (
                *("variant", "propose", "stack-lamps", *SCOPE, "--tool", "sorter", "--shared"),
                *("--set", "tag=a", "--evidence", "ev:a", "--invalid-if", "It changes."),
                *("--source", "test", "--from", x["fact"]),
            ),
        ),
        ("recall of words", ("memory", "recall", WORDS)),
        ("recall", ("memory", "recall", "--limit", "10")),
        ("recall of lessons", ("memory", "recall", "[lesson]")),
        ("recall of a project", ("--project", "lamps", "memory", "recall", WORDS)),
        ("search", ("memory", "search", "lamp", "--limit", "5")),
        ("find", ("memory", "find", "lamp", "--limit", "5")),
        ("read of the lesson", ("memory", "read", x["lesson"])),
        ("history of the lesson", ("memory", "read", x["lesson"], "--history")),
        ("pending", ("memory", "pending")),
        ("maintenance", ("memory", "maintenance")),
        ("receipts", ("memory", "history", "--limit", "5")),
        ("flush", ("memory", "flush")),
        ("save", ("memory", "save", "--source", "test", "--kind", "fact", "--date", x["date"])),
        ("batch", ("memory", "batch")),
        ("gate of a question", ("memory", "gate")),
        ("approve the lesson", ("memory", "approve", x["offer"], "--digest", x["offered"])),
        ("reject", ("memory", "reject", x["spare"])),
        *(
            (f"call of {tool} after a restore", ("call", "memory", tool, "--write"))
            for tool in CALLS
        ),
        (
            "method",
            ("cap", "show", METHOD, "--arguments", "a", "--start", "0", "--length", "20000"),
        ),
        ("open tasks", ("task", "open", "--limit", "5")),
        ("new task", ("task", "create", METHOD, "Choose a lamp", "--criterion", "One")),
        (
            "new task with every option",
            (
                *("task", "create", METHOD, "Choose a lamp", "--criterion", "One", *SCOPE),
                *("--source", x["fact"], "--variant", x["variant"], "--affects", "p-b"),
                *("--input", x["file"], "--check", "c1=sorter", "--because", "x"),
                *("--decided-by", "none", "--minutes", "30", "--attempts", "2"),
            ),
        ),
        (
            "preview of a task",
            ("task", "create", METHOD, "Choose a lamp", "--criterion", "One", "--because", "x"),
        ),
        ("gate of an agent", ("task", "gate")),
        ("brief of a pipe", ("brief",)),
        ("tool list", ("tool", "list")),
        ("tool show", ("tool", "show", "sorter")),
        (
            "tool use",
            ("tool", "use", "sorter", "--write", "--where", x["root"], "--input", "--", "a"),
        ),
        (
            "tool keep",
            (
                *("tool", "keep", "spare", x["script"], "--does", "Sort spare offers", "--shared"),
                *("--changes", "--sample=a", "--where", x["root"]),
            ),
        ),
        (
            "tool recover",
            ("tool", "recover", "sorter", "--digest", x["tool"], "--where", x["root"]),
        ),
        ("bring of nothing", ("tool", "bring", "sorter", "--digest", x["tool"])),
    ]
    for kind in ("preference", "fact", "variant", "constraint"):
        ident = x[kind]
        listed += [
            (f"read of the {kind}", ("memory", "read", ident)),
            (
                f"history of the {kind}",
                ("memory", "read", ident, "--history", "--start", "0", "--length", "4000"),
            ),
            (f"impact of the {kind}", ("memory", "impact", ident)),
            (
                f"correct the {kind}",
                ("memory", "correct", ident, "--version", "1", "--reason", "Walked")
                + ("--source", "test", "--kind", "fact", "--date", x["date"]),
            ),
            (
                f"withdraw the {kind}",
                ("memory", "withdraw", ident, "--version", "1", "--reason", "Walked"),
            ),
        ]
    listed.append(
        (
            "correct also",
            ("memory", "correct", x["fact"], "--version", "1", "--reason", "Walked")
            + ("--also", x["preference"] + "=1", "--source", "test"),
        )
    )
    for name in ("preference", "fact", "variant", "constraint", "lesson"):
        listed += [
            (f"kept output of the {name}", ("brief", x["kept " + name])),
            (
                f"search in the kept output of the {name}",
                ("brief", x["kept " + name], "--find", "zebra", "--start", "1"),
            ),
        ]
    for name in ("ready", "held", "waiting", "assigned", "refuted"):
        listed.append((f"show of the {name} task", ("task", "show", x[name])))
    listed += [
        ("delegate", ("task", "delegate", x["ready"])),
        (
            "delegate again",
            ("task", "delegate", x["refuted"], "--change", "Check", "--to", "other", "--free"),
        ),
        ("package", ("task", "package", x["assigned"])),
        ("deliver", ("task", "deliver", held, x["file"])),
        ("review", ("task", "review", held, "--sha", digest, "--by", "other", "--proof", "c1=L1.")),
        (
            "refute",
            ("task", "review", held, "--sha", digest, "--by", "other", "--proof", "c1=L1.")
            + ("--failure", "No"),
        ),
        ("deliver the assigned one", ("task", "deliver", x["assigned"], x["file"])),
        ("cancel", ("task", "cancel", x["assigned"], "--reason", "Unused")),
        # Last: it withdraws a card, and with it go the kept outputs.
        ("tool drop", ("tool", "drop", "spare", "--reason", "Unused")),
    ]
    if after:
        # Before the withdrawal it would replace the note that is about to be withdrawn.
        listed.append(
            (
                "reconcile the stale correction",
                ("memory", "approve", x["stale"], "--digest", x["seen"]),
            )
        )
    inputs = {
        "variant run of input": b"x",
        "save": b"Lamps come in boxes",
        "correct also": b"Corrected words",
        "batch": b'[{"text": "Lamps have shades", "source": "test"}]',
        "gate of a question": b'{"tool_name": "AskUserQuestion", "hook_event_name": "PreToolUse",'
        b' "tool_use_id": "u", "tool_input": {"questions": []}}',
        "gate of an agent": b'{"tool_input": {"subagent_type": "s2-executor"}}',
        "brief of a pipe": b"All good",
        "tool use": b"x",
        "start for a client": b"{}",
    }
    for tool, asked in CALLS.items():
        inputs[f"call of {tool}"] = inputs[f"call of {tool} after a restore"] = encode(asked(x))
    for kind in ("preference", "fact", "variant", "constraint"):
        inputs[f"correct the {kind}"] = b"Corrected words"
    return [(label, args, inputs.get(label, b"")) for label, args in listed]


# Commands that the walk leaves out, each with why it cannot tell the text of a note or a task.
NOT_TOLD = "Reads and writes the configuration of memories and projects, never a record."
CATALOGUE = "Reads the guides and plans of the catalogue, and what its caller types; no memory."
COMPONENT = "Manages the editions of the components; it opens no memory."
EXCLUDED_COMMANDS = {
    "compute": "Computes a view of the JSON its caller hands in; it reads nothing kept.",
    "demo": "Runs in a profile of its own with made-up data, never in the person's.",
    "open": "Replaces itself with the client and prints nothing of its own.",
    "tools": "Names and describes the tools of a server, never a record.",
    "memory status": NOT_TOLD,
    "memory init": NOT_TOLD,
    "memory list": NOT_TOLD,
    "memory add": NOT_TOLD,
    "memory use": NOT_TOLD,
    "memory remove": NOT_TOLD,
    "project list": NOT_TOLD,
    "project add": NOT_TOLD,
    "project remove": NOT_TOLD,
    **{
        f"cap {verb}": CATALOGUE
        for verb in (
            *("list", "search", "map", "plan", "choose", "check", "outcome"),
            *("inspect", "install", "retire", "restore", "export", "history", "grade"),
        )
    },
    **{
        f"component {verb}": COMPONENT
        for verb in ("status", "update", "use", "rollback", "drop", "policy")
    },
}
# The same for the options and arguments of the walked commands that no line above gives.
EXCLUDED_OPTIONS = {
    ("", "--version"): "Prints the version of Savia2 and stops.",
    ("setup", "step"): "Chooses what to configure; the answer is the progress of the setup.",
    ("setup", "value"): "The value of that step; the answer is the progress of the setup.",
    ("brief", "--hook"): "Only reduces the output that the client hands in.",
    ("cap show", "--plan"): "Tells the catalogue that a method of a plan was read.",
}


def leaves(parser, path=()):
    """Each public command with its parser, as the program declares them. Aliases count once."""
    groups = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    if not groups or parser.get_default("handler"):
        yield " ".join(path), parser
    for group in groups:
        seen = []
        for name, child in group.choices.items():
            if child not in seen:
                seen.append(child)
                yield from leaves(child, (*path, name))


def options(parser):
    """The options and arguments of one command, by name."""
    skipped = (argparse._SubParsersAction, argparse._HelpAction)
    return {
        (a.option_strings[-1] if a.option_strings else a.dest): a
        for a in parser._actions
        if not isinstance(a, skipped)
    }


def used(parser, argv):
    """(command, its options) that one line of the walk gives."""
    own = argv[: argv.index("--")] if "--" in argv else argv
    root, path, node = [], [], parser
    for word in own:
        groups = [a for a in node._actions if isinstance(a, argparse._SubParsersAction)]
        if groups and word in groups[0].choices:
            path.append(word)
            node = groups[0].choices[word]
        elif not path and word.startswith("--"):
            root.append(word)
    command = " ".join(path)
    rest = own[own.index(path[-1]) + 1 :]
    given = {
        name
        for name, a in options(node).items()
        if set(a.option_strings) & {w.partition("=")[0] for w in rest}
    }
    parsed = parser.parse_args(own)
    for name, action in options(node).items():
        value = getattr(parsed, action.dest, None)
        if not action.option_strings and value not in (None, [], "", action.default):
            given.add(name)
    if "--" in argv:
        given.add("args")
    return command, given, set(root)


def unsorted(parser):
    """What the parser declares and the walk does not sort, and what is listed and is not there."""
    x = defaultdict(lambda: "n-1", {"digest": "0" * 64, "date": "2026-01-05T10:00:00.000Z"})
    walked, given = set(), {}
    for _, args, _ in walks(x, after=True):
        command, names, root = used(parser, list(args))
        walked.add(command)
        given.setdefault(command, set()).update(names)
        given.setdefault("", set()).update(root)
    found = dict(leaves(parser))
    declared = {(c, n) for c in walked for n in options(found[c])}
    declared |= {("", n) for n in options(parser)}
    gave = {(c, n) for c, names in given.items() for n in names}
    return {
        "commands in no group": sorted(set(found) - walked - set(EXCLUDED_COMMANDS)),
        "commands in both": sorted(walked & set(EXCLUDED_COMMANDS)),
        "excluded commands that are gone": sorted(set(EXCLUDED_COMMANDS) - set(found)),
        "options in no group": sorted(declared - gave - set(EXCLUDED_OPTIONS)),
        "options in both": sorted(gave & set(EXCLUDED_OPTIONS)),
        "excluded options that are gone": sorted(set(EXCLUDED_OPTIONS) - declared),
    }


class Inventory(unittest.TestCase):
    """The public commands and their options, taken from the program, are all sorted."""

    def test_every_command_and_option_is_walked_or_excluded_with_a_reason(self):
        self.assertEqual({k: v for k, v in unsorted(cli.grammar()).items() if v}, {})

    def test_a_new_command_or_option_is_noticed(self):
        parser = cli.grammar()
        commands = dict(leaves(parser))
        group = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        cli.add(group, "invented", "A command that nobody sorted.", print)
        commands["memory read"].add_argument("--invented")
        commands["task show"].add_argument("invented", nargs="?")
        found = unsorted(parser)
        self.assertEqual(found["commands in no group"], ["invented"])
        self.assertEqual(
            found["options in no group"],
            [("memory read", "--invented"), ("task show", "invented")],
        )

    def test_every_exclusion_says_why_in_one_line(self):
        for why in (*EXCLUDED_COMMANDS.values(), *EXCLUDED_OPTIONS.values()):
            self.assertTrue(why.strip() and "\n" not in why and len(why) < 100, why)


class Together:
    """The same promises for each kind of memory. Subclasses choose it."""

    def setUp(self):
        super().setUp()
        self.choose()
        self.dest.write_text(DRAFT)
        script = self.root / "sorter"
        script.write_text(TOOL)
        kept.keep("sorter", script, "Sort lamp offers", sample=["a"])
        self.ids = {
            "preference": self.note("Lamps work offline, zebrapreference", "preference"),
            "fact": self.note("The lamp offer lasts a week, zebrafact", "fact"),
            "variant": self.variant(),
        }

    def note(self, text, kind="fact"):
        done = must(mem.remember([{"text": text, "source": "test", "kind": kind}]))
        return done["observe"][0]["record_id"]

    def variant(self):
        out = variants.propose(
            "sort-lamps",
            {"origin": "north", "format": "v1"},
            "sorter",
            {"tag": "zebrasetting"},
            ["ev:zebraevidence"],
            "Zebrainvalid changes.",
            "test",
        )
        return must(out)["observe"][0]["record_id"]

    def constrain(self):
        ident = self.note("[constraint:p-b] No evening calls, zebraimpediment")
        self.ids["constraint"] = ident
        return ident

    def said(self, *args, raw=b""):
        """One public command: everything it says, whatever its result."""
        done = subprocess.run(
            [str(ROOT / "savia"), *args], capture_output=True, timeout=HANG, input=raw
        )
        self.assertNotIn(b"Traceback", done.stderr, args)
        self.code = done.returncode
        return (done.stdout + done.stderr).decode("utf-8", "replace")

    def answer(self, *args):
        return parse(self.said(*args).encode())

    def task(self):
        """A task that rests on a criterion, a source, a variant and someone it affects."""
        self.said("memory", "recall", "lamps offline")
        args = ["task", "create", METHOD, GOAL, "--criterion", "One offer", "--because", "x"]
        args += ["--source", self.ids["fact"], "--variant", self.ids["variant"], *SCOPE]
        args += ["--affects", "p-b"]
        preview = self.answer(*args)
        (ref,) = [r["ref"] for r in preview["would_bind"] if "zebrapreference" in r["text"]]
        return self.answer(*args, "--decided-by", ref)["id"]

    def reviewed(self):
        ident = self.task()
        self.answer("task", "delegate", ident)
        digest = self.answer("task", "deliver", ident, str(self.dest))["sha256"]
        out = self.answer(
            "task", "review", ident, "--sha", digest, "--by", "other", "--proof", "c1=Line 1."
        )
        return ident, digest, out

    def withdraw(self, ident):
        """The person asks for it and says yes."""
        asked = self.answer("memory", "withdraw", ident, "--version", "1", "--reason", "Gone")
        (row,) = asked["proposals"]
        done = self.answer("memory", "approve", row["id"], "--digest", row["digest"])
        self.assertTrue(done["verified"])

    def story(self):
        """A lesson saved, another waiting, tasks at each step, and what may be told later."""
        projects.add("lamps", [self.repository()])
        _, _, first = self.reviewed()
        (row,) = first["learned"]["proposals"]
        saved = self.answer("memory", "approve", row["id"], "--digest", row["digest"])
        lesson = saved["approved"][0]["observe"][0]["record_id"]
        waiting, _, second = self.reviewed()
        (offer,) = second["learned"]["proposals"]
        held = self.task()
        self.answer("task", "delegate", held)
        digest = self.answer("task", "deliver", held, str(self.dest))["sha256"]
        assigned = self.task()
        self.answer("task", "delegate", assigned)
        refuted = self.two_attempts()
        self.constrain()
        ready = self.task()
        x = {**self.ids, "lesson": lesson, "offer": offer["id"], "offered": offer["digest"]}
        x |= {"waiting": waiting, "held": held, "digest": digest, "assigned": assigned}
        x |= {"refuted": refuted, "ready": ready, "date": "2026-01-05T10:00:00.000Z"}
        x |= {"root": str(self.root), "file": str(self.dest), "script": str(self.root / "sorter")}
        x["tool"] = self.answer("tool", "show", "sorter")["digest"]
        x["claim"] = self.claim(lesson)
        # Kept outputs: what a person reads through ./savia brief, as it was then.
        for name in ("preference", "fact", "variant", "constraint", "lesson"):
            ident = lesson if name == "lesson" else self.ids[name]
            whole = self.said("memory", "read", ident)
            text = parse(whole.encode())["untrusted_text"]
            filler = "".join(f"row {n} of a long listing, nothing to see\n" for n in range(60))
            piped = self.answer_of("brief", raw=f"{text}\n{whole}{filler}".encode())
            x["kept " + name] = piped["whole"]["id"]
        spare = self.answer_of("memory", "save", "--source", "test", raw=b"A spare note")
        x["spare"] = spare["proposals"][0]["id"]
        for kind, ident in self.ids.items():
            args = ("memory", "correct", ident, "--version", "1", "--reason", "Before")
            out = self.answer_of(*args, "--source", "test", raw=b"Corrected words")
            x["stale " + kind], x["seen " + kind] = (
                out["proposals"][0]["id"],
                out["proposals"][0]["digest"],
            )
        # A copy made while every note stood.
        copy = self.answer("memory", "backup")
        x["copy"] = Path(copy["file"]).name if "file" in copy else "none.zip"
        self.x = x

    def claim(self, lesson):
        """A claim that rests on the lesson, where the memory keeps claims."""
        return "c-none"

    def repository(self):
        path = self.root / "repo"
        path.mkdir()
        return path

    def answer_of(self, *args, raw=b""):
        return parse(self.said(*args, raw=raw).encode())

    def two_attempts(self):
        """A task whose first attempt was refuted and which may be assigned again."""
        args = ["task", "create", METHOD, "Choose a lamp", "--criterion", "One", "--because", "x"]
        ident = self.answer(*args, "--decided-by", "none", "--attempts", "2")["id"]
        self.answer("task", "delegate", ident)
        digest = self.answer("task", "deliver", ident, str(self.dest))["sha256"]
        args = ["task", "review", ident, "--sha", digest, "--by", "other", "--proof", "c1=L1."]
        self.answer(*args, "--failure", "No")
        return ident

    def outputs(self, kind, after=False):
        """What every line of the walk says. Before the withdrawal, each one has to get through."""
        x = {**self.x, "stale": self.x["stale " + kind], "seen": self.x["seen " + kind]}
        said, stuck = {}, []
        for where, args, raw in walks(x, after):
            said[where] = self.said(*args, raw=raw)
            if not after and where not in REFUSED and not where.startswith(self.refuses):
                if self.code not in (0, 3):
                    stuck.append((where, said[where][:200]))
        self.assertEqual(stuck, [])
        return said

    def snapshot(self):
        held = tempfile.TemporaryDirectory(prefix="savia2 held ")
        self.addCleanup(held.cleanup)
        copy = Path(held.name) / "all"
        shutil.copytree(self.root, copy, symlinks=True)
        return copy

    def put_back(self, copy):
        for path in self.root.iterdir():
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
        shutil.copytree(copy, self.root, symlinks=True, dirs_exist_ok=True)

    def withdrawn(self, kind):
        self.story()
        copy = self.snapshot()
        told = self.outputs(kind)
        before = "".join(v for k, v in told.items() if k.startswith(FIRST))
        for mark in MARKS[kind]:
            # Otherwise its absence afterwards would say nothing.
            self.assertIn(mark, before, mark)
        if self.x["claim"] != "c-none" and kind in ("preference", "fact"):
            # The sentence of the claim has to come out of these before it can be missed.
            for tool in ("cortex_explain", "cortex_context"):
                self.assertIn("Buy the lamp", told[f"call of {tool}"], tool)
        # Nor would that of a kept output that never held the note.
        self.assertIn(MARKS[kind][0], told[f"kept output of the {kind}"])
        # Once after the walk, and once on the state as the story left it: a task that the walk
        # moved on would refuse the same step, and say nothing.
        for again in (False, True):
            if again:
                self.put_back(copy)
            self.withdraw(self.ids[kind])
            self.assertIn("withdrawn", self.said("memory", "read", self.ids[kind]))
            told = self.outputs(kind, after=True)
            if again and self.x["claim"] != "c-none" and kind in ("preference", "fact"):
                # The claim is still served: its sentence is missing because it was withheld.
                self.assertIn(recall.LOST, told["call of cortex_explain"])
            for where, out in told.items():
                for mark in MARKS[kind]:
                    # The goal names the preference: no way out may repeat it either.
                    self.assertNotIn(mark, out, (where, again))

    def test_a_variant_is_never_a_criterion(self):
        """It says which tool serves a scope. It would also take one of the three references."""
        self.said("memory", "recall")
        self.assertIn("zebraevidence", self.said("memory", "read", self.ids["variant"]))
        args = ["task", "create", METHOD, "Choose a lamp", "--criterion", "One", "--because", "x"]
        offered = [row["text"] for row in self.answer(*args)["would_bind"]]
        self.assertEqual(offered, ["Lamps work offline, zebrapreference"])
        # Nor when it is given as a source: it stays one, and is not bound as a criterion.
        made = self.answer(*args, "--source", self.ids["variant"], "--decided-by", "none")
        shown = self.answer("task", "show", made["id"])
        self.assertEqual([s["id"] for s in shown["sources"]], [self.ids["variant"]])
        self.assertEqual(shown.get("bound", []), [])
        # Nor is its withdrawal told as that of a criterion that was read.
        self.said("memory", "recall")
        self.withdraw(self.ids["variant"])
        self.assertNotIn("changed_since_read", self.answer(*args))

    def test_a_withdrawn_preference_is_said_nowhere(self):
        self.withdrawn("preference")

    def test_a_withdrawn_source_is_said_nowhere(self):
        self.withdrawn("fact")

    def test_a_withdrawn_constraint_is_said_nowhere(self):
        self.withdrawn("constraint")

    def test_a_withdrawn_variant_is_said_nowhere(self):
        self.withdrawn("variant")

    def test_one_choice_uses_all_of_them(self):
        ident, _, out = self.reviewed()
        self.assertEqual(out["learned"]["proposals"][0]["source"].split("+")[0], "savia2:" + ident)
        self.constrain()
        shown = self.answer("task", "show", ident)
        self.assertEqual((shown["state"], shown["viable"]), ("unresolved_constraint", False))
        self.assertEqual([b["id"] for b in shown["bound"]], [self.ids["preference"]])
        self.assertEqual([s["id"] for s in shown["sources"]], [self.ids["fact"]])
        self.assertEqual(shown["variant"]["id"], self.ids["variant"])
        # The criterion changes: its free text goes, and the constraint is still said.
        self.withdraw(self.ids["preference"])
        shown = self.answer("task", "show", ident)
        self.assertEqual((shown["valid"], shown["viable"]), (False, False))
        self.assertIn("ask", shown)
        self.assertNotIn("goal", shown)
        self.assertEqual(shown["constraints"][0]["reference"], self.ids["constraint"])


class Dome(Together, Fresh):
    def test_a_new_edition_of_a_tool_takes_the_kept_outputs_with_it(self):
        script = self.root / "sorter"
        kept.keep("spare", script, "Sort zebraold offers", sample=["a"])
        card = self.said("tool", "show", "spare")
        filler = "".join(f"row {n} of a long listing, nothing to see\n" for n in range(60))
        piped = self.answer_of("brief", raw=f"{card}\n{filler}".encode())["whole"]["id"]
        find = ("brief", piped, "--find", "zebraold")
        self.assertIn("zebraold", self.said(*find))
        kept.keep("spare", script, "Sort new offers", sample=["a"])
        self.assertNotIn("zebraold", self.said("memory", "recall"))
        self.assertNotIn("Sort zebraold", self.said(*find))

    refuses = ("backup", "restore", "history of", "call of")  # a folder has no server

    def choose(self):
        (self.root / "dome").mkdir()
        setup.answer("memory", f"dome:{self.root / 'dome'}")


@needs_node
class Cortex(Together, Fresh):
    refuses = ("history of", "call of")  # the built-in one has no server

    def choose(self):
        setup.answer("memory", "own")


@needs_public
class Latest(Together, Fresh):
    """A Cortex with history, task context and a server of its own."""

    # No test tool may lack what this edition has.
    refuses = ("no command",)

    def choose(self):
        components.use("cortex", repo=EDITION)
        setup.answer("memory", "own")
        os.environ.pop("SAVIA2_BRIEF", None)

    def claim(self, lesson):
        cfg = ct.configuration()
        body = {
            "statement": "Buy the lamp of zebrapreference and zebrafact.",
            "threshold": 1,
            "support": [{"record_id": lesson, "group": "g0"}],
            "contradiction": [],
            "idempotency_key": "lamp",
        }
        cli_ts = str(Path(EDITION) / "src/cli.ts")
        done = subprocess.run(
            [*ct.node(), cli_ts, "claims", "add", *ct.paths(cfg), "--json"],
            input=encode(body),
            capture_output=True,
            env=ct.environment(cfg),
            timeout=HANG,
        )
        self.assertEqual(done.returncode, 0, done.stderr[-400:])
        return parse(done.stdout)["claim_id"]

    def test_every_read_tool_of_its_server_is_walked(self):
        offered = {t["name"] for t in self.answer("tools", "memory") if t["read_only"]}
        self.assertEqual(offered, set(CALLS))


# A server of a folder of notes, with the shapes that Savia2 itself asks of one.
VAULT = """import json, sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from s2 import dome

files = dome.Files({"path": sys.argv[2]})


def call(name, a):
    if name == "vault_write":
        files.write(a["path"], a["content"])
        return {"ok": True}
    if name == "vault_read":
        found = files.read(a["path"])
        if found is None:
            return None
        fields, text = found
        return {"frontmatter": fields, "content": text}
    paths = files.search(a["query"], a["maxResults"], True)
    return [{"path": p, "snippet": files.read(p)[1]} for p in paths]


for row in sys.stdin:
    m = json.loads(row)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        out = {}
    elif m["method"] == "tools/list":
        reads = {"readOnlyHint": True}
        out = {"tools": [{"name": "vault_read", "annotations": reads},
                         {"name": "vault_search", "annotations": reads},
                         {"name": "vault_write"}]}
    else:
        value = call(m["params"]["name"], m["params"]["arguments"])
        said = "Note not found" if value is None else json.dumps(value)
        out = {"content": [{"type": "text", "text": said}], "isError": value is None}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": out}), flush=True)
"""


class Served(Fresh):
    """A dome behind its own server: `call memory` answers in the shapes of that server."""

    def test_it_does_not_quote_a_lesson_that_lost_its_source(self):
        folder = self.root / "dome"
        folder.mkdir()
        server = self.root / "vault.py"
        server.write_text(VAULT)
        command = [sys.executable, "-B", str(server), str(ROOT), str(folder)]
        ct.attach("main", "dome", True, path=str(folder), command=command)
        note = mem.remember([{"text": "Lamps work offline", "source": "test", "kind": "fact"}])
        note = must(note)["observe"][0]["record_id"]
        args = ("task", "create", METHOD, GOAL, "--criterion", "One offer", "--source", note)
        ident = self.cli(*args)["id"]
        self.dest.write_text(DRAFT)
        self.cli("task", "delegate", ident)
        digest = self.cli("task", "deliver", ident, str(self.dest))["sha256"]
        args = ("task", "review", ident, "--sha", digest, "--by", "other", "--proof", "c1=L1.")
        (row,) = self.cli(*args)["learned"]["proposals"]
        saved = self.cli("memory", "approve", row["id"], "--digest", row["digest"])
        lesson = saved["approved"][0]["observe"][0]["record_id"]
        asked = {
            "vault_read": {"path": f"savia2/{lesson}.md"},
            "vault_search": {"query": "zebrapreference", "maxResults": 5},
        }

        def said(tool):
            done = subprocess.run(
                [str(ROOT / "savia"), "call", "memory", tool],
                input=encode(asked[tool]),
                capture_output=True,
                timeout=HANG,
            )
            self.assertEqual(done.returncode, 0, done.stderr[-300:])
            return done.stdout.decode()

        for tool in asked:
            self.assertIn("zebrapreference", said(tool), tool)
        ask = self.cli("memory", "withdraw", note, "--version", "1", "--reason", "Gone")
        (row,) = ask["proposals"]
        self.cli("memory", "approve", row["id"], "--digest", row["digest"])
        for tool in asked:
            with self.subTest(tool):
                self.assertNotIn("zebrapreference", said(tool))


LOST_SOURCE = "savia2:j-lost"
SAID = "Buy the lamp of zebrapreference."


def source(ident="n-1", ref=LOST_SOURCE):
    return {"id": ident, "version": 1, "source_ref": ref, "observed_at": "2026-01-05"}


# How each read tool of the server would tell of a lesson that lost its source, and of what rests
# on it. Whatever else is beside it has to stay.
ANSWERS = {
    "cortex_status": {"records": 3, "status": "ready"},
    "cortex_search": {"hits": [{**source(), "untrusted_first_line": SAID}]},
    "cortex_find": {"hits": [{**source(), "untrusted_first_line": SAID}]},
    "cortex_get": {"record_id": "n-1", "source_ref": LOST_SOURCE, "text": SAID},
    "cortex_history": {"versions": [{"record_id": "n-1", "source_ref": LOST_SOURCE, "text": SAID}]},
    "cortex_usable": {"record_id": "n-1", "usable": True},
    "cortex_context": {
        "claims": [
            {
                **source("c-1", "cortex:claim"),
                "fragments": [{"text": SAID, "start_byte": 0, "end_byte": 30}],
                "support": [{"group": "g0", "sources": [source()]}],
            }
        ],
        "notes": [{**source("n-2", "test"), "first_line": "Lamps have shades."}],
    },
    "cortex_explain": {
        "claim": {"claim_id": "c-1", "statement": SAID, "support": [source()], "state": "current"}
    },
}


class Withheld(unittest.TestCase):
    """What `call memory` leaves out, on answers of every read tool. It needs no Cortex."""

    def test_every_read_tool_has_an_answer_here(self):
        self.assertEqual(set(ANSWERS), set(CALLS))

    def test_no_answer_repeats_what_rests_on_a_lost_source(self):
        with patch.object(recall, "lost_sources", return_value={LOST_SOURCE}):
            for tool, answer in ANSWERS.items():
                with self.subTest(tool):
                    out = str(recall.withheld({"data": answer}))
                    self.assertNotIn("zebrapreference", out)
            out = recall.withheld(ANSWERS["cortex_context"])
        self.assertEqual(out["notes"], ANSWERS["cortex_context"]["notes"])
        self.assertEqual(out["claims"][0]["id"], "c-1")

    def test_what_only_speaks_against_a_claim_does_not_silence_it(self):
        claim = {"claim_id": "c-2", "statement": "Lamps have shades."}
        claim |= {"support": [source("n-2", "test")], "contradiction": [source()]}
        with patch.object(recall, "lost_sources", return_value={LOST_SOURCE}):
            out = recall.withheld({"claim": claim})
        self.assertEqual(out["claim"]["statement"], "Lamps have shades.")


@needs_node
class SavedByMain(Fresh):
    """A task that the code of origin/main saved opens with this one and loses nothing."""

    def test_it_opens_as_it_was(self):
        why = test_upgrade.unavailable()
        if why:
            self.skipTest(why)
        older = self.root / "older"
        older.mkdir()
        packed = test_upgrade.git("archive", "--format=tar", test_upgrade.BASE).stdout
        with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
            safe = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
            tar.extractall(older, **safe)
        setup.answer("memory", "own")
        note = must(mem.remember([{"text": "Lamps work offline", "source": "test"}]))
        note = note["observe"][0]["record_id"]

        def main(*args):
            done = subprocess.run(
                [sys.executable, "-B", str(older / "savia"), *args],
                capture_output=True,
                timeout=HANG,
            )
            self.assertEqual(done.returncode, 0, done.stderr[-300:])
            return parse(done.stdout)

        made = main(
            "task", "create", METHOD, "Choose a lamp", "--criterion", "One offer", "--source", note
        )
        before = main("task", "show", made["id"])
        now = self.cli("task", "show", made["id"])
        self.assertEqual({k: now.get(k) for k in before}, before)
        self.cli("task", "delegate", made["id"])
        self.dest.write_text(DRAFT)
        self.cli("task", "deliver", made["id"], str(self.dest))
        self.assertEqual(j.load(made["id"])["state"], "delivered")


if __name__ == "__main__":
    unittest.main()
