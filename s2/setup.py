"""Setup assistant. It asks only what is missing, and what is missing is read from the real state.

There is no "finished" mark to trust: an interrupted, partial or later broken setup reopens at the
step that needs it. A terminal gets questions; an agent gets the same step as JSON.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from . import brains, components, memory, projects
from . import transport as ct
from .base import ROOT, Stop, home, lock, need, read, save


def found(theirs=None):
    """Memories already on this computer, looking only in the usual places."""
    me, state = Path.home(), Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    places = [me / n for n in ("savia-cortex", "cortex", "my-cortex", ".savia-cortex")]
    places += sorted((state / "savia2").glob("*/cortex"))
    # The default memory has its own option.
    known = (home() / "cortex", Path(theirs["home"]) if theirs else None)
    out = [
        {"value": f"cortex:{p}", "label": f"Your existing Cortex in {p}"}
        for p in places
        if p not in known and (p / "scope.json").is_file() and (p / "cortex.sqlite").is_file()
    ]
    lists = [os.environ.get("SAVIA_VAULTS_DOMES"), me / "savia/savia-vaults.domes.json"]
    lists += [me / "savia-vaults.domes.json", ROOT.parent / "savia/savia-vaults.domes.json"]
    for f in dict.fromkeys(Path(x) for x in lists if x):
        try:
            domes = json.loads(f.read_bytes())["domes"] if f.is_file() else {}
        except (ValueError, KeyError, TypeError):
            continue
        for name, d in domes.items():
            folder = (f.parent / str(d.get("path", ""))).resolve()
            if folder.is_dir():
                level = d.get("confidentiality", "no level")
                label = f"The dome {name} ({level}) in {folder}"
                out.append({"value": f"dome:{folder}", "label": label})
    return list({o["value"]: o for o in out}.values())


def memory_step():
    try:
        if brains.table()["default"]:
            cfg = ct.configuration()
            if cfg["kind"] != "dome":
                return None
            need(not cfg["path"] or Path(cfg["path"]).is_dir(), "The dome folder is missing.")
            return None
        problem = None
    except Stop as e:
        problem = str(e)
    return memory_question(problem)


def default_memory():
    """The default memory of the person, or None if this Cortex does not say where it is."""
    try:
        return ct.where()
    except (Stop, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return None


def default_option(theirs):
    """One store for every program of the person is offered first, whether it is there or not."""
    if not theirs or theirs["lost"]:
        return []
    value, what = "new-default", "Create the default Cortex of this computer"
    if theirs["exists"]:
        value, what = "default", "Your default Cortex"
    label = f"{what}, in {theirs['home']} (recommended). One for all your programs: {ct.SHARED}"
    return [{"value": value, "label": label}]


def beside(aside):
    """Whether who uses another Cortex by default has the default one as well. Nothing is touched.

    What takes time is asked in the executor given. Returns a function that waits for the answer.
    """
    name = brains.table()["default"]
    # The memory of one project is apart on purpose.
    if not name or brains.current() != name:
        return dict
    entry, engine = brains.entry(name), ct.engine()
    if entry["kind"] == "dome" or entry.get("shared"):
        return dict
    cfg = ct.configuration(name)
    if cfg.get("shared"):
        return dict
    asked = aside.submit(ct.where, engine, 8)

    def answer():
        found = asked.result()
        if not found or not found["exists"]:
            return {}
        if Path(found["database"]).resolve() == Path(ct.paths(cfg)[1]):
            return {}
        return {
            "default_memory": {
                "home": found["home"],
                "state": "There is also a default Cortex for all the programs of the person: "
                f"{ct.SHARED}. Savia2 goes on with the memory it had. Nothing was joined, moved "
                "or deleted.",
                "join": ct.joining(cfg, found, engine["repo"]),
                "then": f"{ct.JOIN} Once joined, to use it here: ./savia memory add {name} --shared",
            }
        }

    return answer


def memory_question(problem=None):
    question = "Where should Savia2 keep what it learns, and recover it from?"
    theirs = default_memory()
    if theirs and theirs["lost"]:
        lost = ct.LOST_DEFAULT.format(theirs["home"])
        problem = f"{problem} {lost}" if problem else lost
    options = [
        *default_option(theirs),
        *found(theirs),
        {"value": "own", "label": "A new private space on this computer, with Cortex"},
        {
            "value": "cortex:PATH",
            "label": "Another Cortex: folder with scope.json and cortex.sqlite",
        },
        {"value": "dome:PATH", "label": "A dome or brain: a folder of Markdown notes"},
    ]
    return ask("memory", question, options, problem)


def evolution_step():
    data = components.state()
    if data["policy"] == "offline" or (
        data["policy"] and set(components.SPEC) <= set(data["in_use"])
    ):
        return None
    return evolution_question(memo().get("problem"))


def evolution_question(problem=None):
    question = "How should Savia2 receive the improvements of the open catalogue and of Cortex?"
    options = [
        {
            "value": "review",
            "label": "Only when you ask, with ./savia component update (recommended)",
        },
        {
            "value": "follow",
            "label": "On their own: check once a day, rehearse each edition and adopt it if it "
            "passes. Runs new code from those two repositories without asking",
        },
        {"value": "offline", "label": "Never: built-in engine and six local methods, no network"},
    ]
    return ask("evolution", question, options, problem)


def project_step():
    if projects.table() or memo().get("project") == "none":
        return None
    return project_question()


def project_question(problem=None):
    question = "Which project will you work on first, and in which repositories?"
    options = [
        {"value": "NAME=PATH,PATH", "label": "For example shop=~/code/shop-web,~/code/shop-api"},
        {"value": "none", "label": "None for now. Add them later with ./savia project add"},
    ]
    return ask("project", question, options, problem)


def ask(step, question, options, problem=None):
    out = {"step": step, "question": question, "options": options}
    if problem:
        out["problem"] = problem
    return {**out, "answer_with": f"./savia setup {step} VALUE"}


STEPS = (memory_step, evolution_step, project_step)


QUESTIONS = {
    "memory": memory_question,
    "evolution": evolution_question,
    "project": project_question,
}
FILES = {"memory": "memory.json", "evolution": "components.json", "project": "projects.json"}


def pending():
    out = []
    for name, step in zip(FILES, STEPS):
        try:
            missing = step()
        except Exception as e:
            # A damaged file. Answering the step again sets it aside and writes a new one.
            why = str(e) if isinstance(e, Stop) else f"The private file {FILES[name]} is damaged."
            missing = QUESTIONS[name](why)
        if missing:
            out.append(missing)
    return out


CHECKS = {
    "memory.json": brains.table,
    "components.json": components.state,
    "projects.json": projects.table,
}


def set_aside(step):
    for name in (FILES[step], "setup.json"):
        try:
            read(home() / name, {})
            CHECKS.get(name, dict)()
        except Exception:
            (home() / name).rename(home() / (name + ".damaged"))


def memo():
    try:
        return read(home() / "setup.json", {})
    except Stop:
        return {}


def note(**changes):
    with lock():
        save(home() / "setup.json", {**memo(), **changes})


def answer(step, value):
    need(step in ("memory", "evolution", "project"), "Unknown step.")
    set_aside(step)
    done = {"memory": set_memory, "evolution": set_evolution, "project": set_project}[step](value)
    return {"done": done, **progress()}


def set_memory(value):
    kind, _, where = value.partition(":")
    alone = kind in ("own", "default", "new-default")
    need(alone or where not in ("", "PATH"), "Give the folder after the colon.")
    if kind in ("default", "new-default"):
        if kind == "new-default":
            ct.create_default()
        out = ct.attach("main", "shared", True)
    elif kind == "own":
        ct.node()
        brains.put("main", {"kind": "own"}, True)
        out = ct.prepare("main")
    elif kind == "cortex":
        out = ct.attach("main", "cortex", True, directory=where)
    elif kind == "dome":
        out = ct.attach("main", "dome", True, path=where)
    else:
        raise Stop("Choose default, own, cortex:PATH or dome:PATH.")
    waiting = memory.flush()
    return {**out, **({"outbox": waiting} if waiting["delivered"] or waiting["waiting"] else {})}


def set_evolution(value):
    need(value in ("follow", "review", "offline"), "Choose follow, review or offline.")
    components.set_policy(value)
    if value == "offline":
        note(problem=None)
        return components.status()
    absent = [n for n in components.SPEC if n not in components.state()["in_use"]]
    report = components.update(absent) if absent else {}
    failed = [f"{n}: {r['reason']}" for n, r in report.items() if "reason" in r]
    note(problem=" ".join(failed) or None)
    return {**components.status(), **({"failed": failed} if failed else {})}


def set_project(value):
    if value == "none":
        note(project="none")
        return {"project": None}
    name, _, paths = value.partition("=")
    need(paths, "Write NAME=PATH, with commas between repositories.")
    return projects.add(name.strip(), [p.strip() for p in paths.split(",") if p.strip()])


def progress():
    left = pending()
    if left:
        return {"complete": False, "steps_left": len(left), "next": left[0]}
    return {"complete": True, "try": ["./savia open", "./savia start", "./savia doctor"]}


def interview():
    """The same steps, one question at a time, for a person at a terminal."""
    out = sys.stderr
    print("Savia2 setup. Ctrl+C to leave; it resumes where you left it.\n", file=out)
    while left := pending():
        step = left[0]
        if step.get("problem"):
            print(f"Pending because: {step['problem']}\n", file=out)
        print(step["question"], file=out)
        for i, o in enumerate(step["options"], 1):
            print(f"  {i}. {o['label']}", file=out)
        print("Number, or the value itself: ", end="", file=out, flush=True)
        try:
            typed = input().strip()
        except EOFError:
            break
        if typed.isdigit() and 0 < int(typed) <= len(step["options"]):
            typed = step["options"][int(typed) - 1]["value"]
        if "PATH" in typed:
            print(f"Write it with your own folder, like {typed}: ", end="", file=out, flush=True)
            typed = input().strip()
        try:
            done = answer(step["step"], typed)["done"]
        except (Stop, ValueError, OSError, subprocess.TimeoutExpired) as e:
            print(f"\n{e if isinstance(e, Stop) else 'That did not work.'}\n", file=out)
            continue
        if done.get("failed"):
            print("\n" + "\n".join(done["failed"]) + "\n", file=out)
            break
        print("Done.\n", file=out)
    return progress()
