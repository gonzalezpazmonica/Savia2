#!/usr/bin/env python3
"""Does Savia2 save tokens? The same tasks with a clean client (A) and with Savia2 (B).

It uses your real account and stops at the amount you set. Data are made up, answers are checked by
this program and nothing is written in your profile or in your projects.

  python3 -B tools/trial.py --plan               # what it would do, without spending
  python3 -B tools/trial.py --budget 5 --model sonnet
  python3 -B tools/trial.py --report             # read again the last results
"""

import argparse
import json
import math
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from s2.base import VERSION, Stop, need

# The same for both. Enough to compute with programs, so that A is not made worse on purpose.
PROGRAMS = (
    "python3 awk sort uniq wc grep rg jq head tail cat ls find sed cut tr diff git sqlite3 date "
    "echo printf"
).split()
FORMAT = (
    "\n\nThe files are in {where}. Do not change them. Finish with one line of JSON and nothing "
    'after it: {{"answer": …}}'
)
SECONDS = 600


# Cases. Each one writes its files and returns what is asked and the right answer.


def sales(rng, d):
    shops, rows = ["Lugo", "Vigo", "Ourense", "Ferrol"], ["date,shop,product,units,price"]
    total = 0
    for _ in range(4000):
        day = date(2026, 1, 1) + timedelta(days=rng.randrange(300))
        shop, units, cents = rng.choice(shops), rng.randrange(1, 9), rng.randrange(100, 9900)
        rows.append(f"{day},{shop},p{rng.randrange(80)},{units},{cents / 100:.2f}")
        total += units * cents if shop == "Vigo" and day.month == 5 else 0
    (d / "sales.csv").write_text("\n".join(rows) + "\n")
    return (
        "What is the total amount (units × price) sold in Vigo in May 2026 in sales.csv? "
        "A number with two decimals.",
        total / 100,
    )


def orders(rng, d):
    names = [f"Customer {i:03}" for i in range(300)]
    (d / "customers.csv").write_text(
        "id;name;region\n"
        + "".join(f"{i};{n};{'north' if i % 3 else 'south'}\n" for i, n in enumerate(names))
    )
    spent, rows = {}, []
    for i in range(3000):
        who, amount = rng.randrange(300), rng.randrange(10, 5000)
        state = rng.choice(["paid", "paid", "paid", "cancelled"])
        rows.append({"order": i, "customer_id": who, "amount": amount, "state": state})
        if state == "paid" and who % 3 == 0:
            spent[who] = spent.get(who, 0) + amount
    (d / "orders.json").write_text(json.dumps(rows))
    best = max(spent, key=lambda k: (spent[k], -k))
    return (
        "Which customer of the south region has the highest total of paid orders? Orders are in "
        "orders.json and customers in customers.csv. Answer with the name.",
        names[best],
    )


def log(rng, d):
    rows, kinds = [], ["cache miss for key {}", "request {} done in 12 ms", "user {} signed in"]
    bad = {
        "payment {} refused by bank": 41,
        "timeout after {} ms calling stock": 67,
        "disk {} is full": 9,
    }
    lines = [k for k, n in bad.items() for _ in range(n)] + [rng.choice(kinds) for _ in range(9000)]
    rng.shuffle(lines)
    for i, k in enumerate(lines):
        level = "ERROR" if k in bad else "INFO"
        rows.append(
            f"2026-03-01T{i // 3600:02}:{i // 60 % 60:02}:{i % 60:02}Z {level} "
            + k.format(rng.randrange(10**6))
        )
    (d / "app.log").write_text("\n".join(rows) + "\n")
    return (
        "app.log has several kinds of errors. How many different kinds are there, and how many "
        "times does the most frequent one appear? Answer with a list: [kinds, times].",
        [3, 67],
    )


def results(rng, d):
    failed = []
    for n in range(14):
        cases = []
        for i in range(60):
            name = f"case_{n:02}_{i:02}"
            if rng.random() < 0.01 or (n, i) == (3, 7):
                failed.append(name)
                cases.append(
                    f'<testcase classname="s{n}" name="{name}" time="0.1"><failure message="expected 3"/></testcase>'
                )
            else:
                cases.append(
                    f'<testcase classname="s{n}" name="{name}" time="0.1"><system-out>failure handled</system-out></testcase>'
                )
        (d / f"suite{n:02}.xml").write_text("<testsuite>\n" + "\n".join(cases) + "\n</testsuite>\n")
    return (
        "Which tests failed in these JUnit XML files? Answer with the list of their names.",
        failed,
    )


def links(rng, d):
    pages = [f"page{i:02}.md" for i in range(45)]
    broken = {12: "page77.md", 30: "guide/start.md"}
    for i, p in enumerate(pages):
        body = [f"# Page {i}", ""]
        for _ in range(25):
            body.append(
                f"See [this]({rng.choice(pages)}) and [that](#page-{i}). " + "Some text. " * 6
            )
        if i in broken:
            body.insert(9, f"More in [the guide]({broken[i]}).")
        if i == 21:
            body += ["```", "[an example](not-a-link.md)", "```"]
        (d / p).write_text("\n".join(body) + "\n")
    return (
        "Which relative links in these Markdown files lead to a file that does not exist? Ignore "
        "code blocks. Answer with the list of targets, as written.",
        sorted(broken.values()),
    )


def configuration(rng, d):
    before = {
        f"service{i:02}": {f"key{k:02}": rng.randrange(1000) for k in range(20)} for i in range(40)
    }
    after = json.loads(json.dumps(before))
    changed = ["service07.key03", "service22.key11", "service38.key00"]
    for path in changed:
        a, b = path.split(".")
        after[a][b] += 1
    keys = list(after)
    rng.shuffle(keys)
    (d / "before.json").write_text(json.dumps(before, indent=1))
    (d / "after.json").write_text(json.dumps({k: after[k] for k in keys}, indent=1))
    return (
        "Which values differ between before.json and after.json? The order of the keys does not "
        'matter. Answer with the list of paths, such as "service00.key00".',
        changed,
    )


def code(rng, d):
    rows, public = ["namespace Shop;", "", "public class Billing", "{"], 0
    for i in range(160):
        kind = rng.choice(["public", "public", "private", "internal"])
        public += kind == "public"
        rows.append(f"    // public void Old{i}() was removed")
        rows.append(f"    {kind} decimal Step{i}(decimal amount, int days)")
        rows += [
            "    {",
            *(f"        amount += {rng.randrange(99)} * days;" for _ in range(9)),
            "        return amount;",
            "    }",
            "",
        ]
    (d / "Billing.cs").write_text("\n".join([*rows, "}"]) + "\n")
    return (
        "How many public methods does the class in Billing.cs have? Answer with a number.",
        public,
    )


def days(rng, d):
    off = ["2026-04-02", "2026-04-03", "2026-05-01", "2026-05-15", "2026-06-24"]
    (d / "holidays.txt").write_text("\n".join(off) + "\n")
    start, end = date(2026, 3, 11), date(2026, 7, 17)
    span = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    return (
        "How many working days are there from 2026-03-11 to 2026-07-17, both included, without "
        "weekends or the days in holidays.txt? Answer with a number.",
        sum(x.weekday() < 5 and x.isoformat() not in off for x in span),
    )


def minutes(rng, d):
    (d / "minutes.md").write_text(
        "# Meeting\n\nAna: could we publish on Friday 12 June?\nLuis: too soon for me.\n"
        "Ana: then Wednesday the 17th. Agreed?\nLuis: agreed.\nEva: I would still prefer the 12th.\n"
        "Ana: noted, but we keep what we agreed.\n"
    )
    return (
        "On which date did they agree to publish, according to minutes.md? The year is 2026. "
        "Answer as YYYY-MM-DD.",
        "2026-06-17",
    )


def port(rng, d):
    (d / "app.ini").write_text("[web]\nhost = localhost\nport = 8443\n\n[db]\nport = 5432\n")
    return "Which port does the web section of app.ini use? Answer with a number.", 8443


CASES = {
    f.__name__: f
    for f in (sales, orders, log, results, links, configuration, code, days, minutes, port)
}
# Nothing to compute: they show what Savia2 costs when it has nothing to give.
CONTROLS = ("minutes", "port")


def plain(rows):
    return sorted(str(x).strip().casefold() for x in rows)


def right(answer, expected):
    if type(expected) is list:
        same = (
            [str(x) for x in answer] == [str(x) for x in expected]
            if type(answer) is list
            else False
        )
        numbers = all(type(x) is int for x in expected)
        return same if numbers else type(answer) is list and plain(answer) == plain(expected)
    if type(expected) in (int, float):
        try:
            return math.isclose(float(str(answer).replace(",", "")), expected, abs_tol=0.006)
        except ValueError:
            return False
    return str(answer).strip().casefold() == str(expected).casefold()


def said(text):
    """The last {"answer": …} of the reply, or nothing."""
    decoder = json.JSONDecoder()
    for m in reversed(list(re.finditer(r"\{", text or ""))):
        try:
            value = decoder.raw_decode(text[m.start() :])[0]
        except (ValueError, RecursionError):
            continue
        if type(value) is dict and "answer" in value:
            return value["answer"]
    return None


# The two harnesses.


def savia(copy, env, *args, stdin=""):
    done = subprocess.run(
        [str(copy / "savia"), *args],
        env=env,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=900,
    )
    need(
        done.returncode == 0, "Savia2 could not be prepared: " + (done.stderr or done.stdout)[:300]
    )
    return json.loads(done.stdout)


def harness(tmp, catalogue):
    """A copy of Savia2 with a profile of its own, and the tools of the catalogue already approved."""
    copy, state = tmp / "savia2", tmp / "profile"
    names = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True
    )
    need(names.returncode == 0, "Run it from a clone of Savia2.")
    for row in filter(None, names.stdout.splitlines()):
        if (ROOT / row).is_file():
            (copy / row).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / row, copy / row)
    env = {k: v for k, v in os.environ.items() if not k.startswith("SAVIA2_")}
    env.update(SAVIA2_HOME=str(state))
    (tmp / "notes").mkdir()
    savia(copy, env, "setup", "memory", f"dome:{tmp / 'notes'}")
    savia(copy, env, "setup", "project", "none")
    if catalogue:
        savia(copy, env, "component", "use", "catalog", "--repo", str(catalogue))
        for ident in savia(copy, env, "tool", "list").get("in_catalogue", []):
            command = savia(copy, env, "tool", "bring", ident)["next"].split()
            savia(copy, env, *command[1:])
    savia(copy, env, "component", "policy", "offline")
    return copy, env


def session(cli, variant, prompt, where, copy, env, model, cap):
    """One whole session of the client. What it used and what it answered."""
    allowed = [f"Bash({p} *)" for p in PROGRAMS] + ["Read", "Glob", "Grep"]
    if variant == "B":
        allowed += ["Bash(./savia *)", f"Bash({copy}/savia *)"]
    command = [
        cli,
        "--no-session-persistence",
        "--strict-mcp-config",
        "--setting-sources=project",
        "--tools=Bash,Read,Glob,Grep",
        "--allowedTools=" + ",".join(allowed),
        f"--add-dir={where}",
        f"--max-budget-usd={cap:.4f}",
        "--output-format=json",
        *([f"--model={model}"] if model else []),
        "-p",
        prompt,
    ]
    env = {
        **env,
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
        "SAVIA2_PROJECT": "trial" if variant == "B" else "",
    }
    try:
        done = subprocess.run(
            command,
            cwd=copy if variant == "B" else where,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise Stop(
            f"A session took over {SECONDS} s. Its cost is unknown, so the trial stops."
        ) from None
    try:
        data = json.loads(done.stdout)
        used = list(data["modelUsage"].values())
        cost = float(data["total_cost_usd"])
    except (ValueError, KeyError, TypeError, AttributeError):
        detail = (done.stderr or done.stdout).strip()[:300]
        raise Stop(
            "The client gave no measurement, so the trial stops. It said: " + detail
        ) from None

    def total(*keys):
        return sum(int(u.get(k) or 0) for u in used for k in keys)

    need(
        cost > 0 or not total("inputTokens", "outputTokens"),
        "The client does not estimate the cost of this model, so the budget cannot be kept.",
    )
    return {
        "usd": cost,
        "read": total("inputTokens", "cacheCreationInputTokens", "cacheReadInputTokens"),
        "new": total("inputTokens", "cacheCreationInputTokens"),
        "written": total("outputTokens"),
        "turns": data.get("num_turns"),
        "denied": len(data.get("permission_denials") or []),
        "models": sorted(data["modelUsage"]),
        "end": data.get("subtype"),
        "answer": said(data.get("result")),
        "error": str(data.get("result"))[:300] if data.get("is_error") else None,
    }


# The trial.


def load(path):
    rows = []
    for row in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            rows.append(json.loads(row))
        except ValueError:
            continue  # a line cut by an interruption
    return rows


def catalogue_of(asked):
    """The edition you already use, so that nothing is downloaded."""
    if asked:
        return Path(asked).expanduser().resolve()
    from s2 import components

    try:
        entry = components.ready("catalog")
    except Stop:
        entry = None
    need(
        entry,
        "The trial needs the catalogue, because its tools are part of what is measured. Run "
        "./savia setup, or give a copy with --catalogue.",
    )
    return Path(entry["path"])


def trial(a, cli, path):
    names = a.cases or list(CASES)
    version = subprocess.run(
        [cli, "--version"], capture_output=True, text=True, timeout=60
    ).stdout.strip()
    setting = {"model": a.model or "default", "client": version, "savia2": VERSION}
    rows = load(path)
    need(
        all(r["setting"] == setting for r in rows),
        "These results belong to another model or version. Use another file with --output.",
    )
    done = {(r["case"], r["repeat"], r["variant"]) for r in rows if r["end"] == "success"}

    def left():
        return a.budget - sum(r["usd"] for r in rows)

    with tempfile.TemporaryDirectory(prefix="savia2-trial-") as t:
        tmp = Path(t).resolve()
        copy, env = harness(tmp, catalogue_of(a.catalogue))
        for repeat in range(1, a.repeat + 1):
            for position, name in enumerate(names):
                where = tmp / "data" / f"{name}-{repeat}"
                where.mkdir(parents=True)
                question, expected = CASES[name](random.Random(f"{name}-{repeat}"), where)
                prompt = question + FORMAT.format(where=where)
                savia(copy, env, "project", "add", "trial", "--repo", str(where))
                # The one that goes first may leave a warm cache, so they take turns.
                order = "AB" if (position + repeat) % 2 else "BA"
                for variant in order:
                    if (name, repeat, variant) in done:
                        continue
                    most = max((r["usd"] for r in rows), default=0.02)
                    if left() < most:
                        print(f"Stopped: {left():.2f} USD left may not cover another session.")
                        return rows
                    got = session(cli, variant, prompt, where, copy, env, a.model, left())
                    row = {"case": name, "repeat": repeat, "variant": variant, "setting": setting}
                    row.update(got, right=right(got["answer"], expected))
                    rows.append(row)
                    with path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(row) + "\n")
                    print(
                        f"{name} {repeat} {variant}: {'right' if row['right'] else 'WRONG'}, "
                        f"{row['read']} read, {row['written']} written, {row['usd']:.4f} USD. "
                        f"Left {left():.2f}",
                        flush=True,
                    )
                    need(
                        not got["error"] or got["end"] == "error_max_budget_usd",
                        "The client failed, so the trial stops: " + str(got["error"]),
                    )
                    if got["end"] == "error_max_budget_usd":
                        print("Stopped: the budget is spent.")
                        return rows
                savia(copy, env, "project", "remove", "trial")
                whole = 2 * len(names) * a.repeat
                spent = a.budget - left()
                print(
                    f"At this pace, the {whole} sessions cost {spent / len(rows) * whole:.2f} USD."
                )
    return rows


def chance(wins, losses):
    """How often a coin would give a result at least this uneven (two-sided sign test)."""
    n = wins + losses
    if not n:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(max(wins, losses), n + 1)) / 2**n)


def report(rows):
    """Only complete pairs count. A case is one observation, however many times it was repeated."""
    pairs = {}
    for r in rows:
        if r["end"] == "success":
            pairs.setdefault((r["case"], r["repeat"]), {})[r["variant"]] = r
    pairs = {k: v for k, v in pairs.items() if set(v) == {"A", "B"}}
    need(pairs, "There is no complete pair yet.")
    cases = {}
    for (name, _), pair in pairs.items():
        cases.setdefault(name, []).append(pair)

    def middle(group, v, k):
        return statistics.median(p[v][k] for p in group)

    table = {
        name: {
            "pairs": len(group),
            "right": [sum(p[v]["right"] for p in group) for v in "AB"],
            **{
                k: [round(middle(group, v, k), 4) for v in "AB"] for k in ("read", "written", "usd")
            },
        }
        for name, group in cases.items()
    }
    total = {}
    for v in "AB":
        mine = [p[v] for p in pairs.values()]
        hits = sum(r["right"] for r in mine)
        total[v] = {
            "right": f"{hits} of {len(mine)}",
            "usd": round(sum(r["usd"] for r in mine), 4),
            "usd_per_right_answer": round(sum(r["usd"] for r in mine) / hits, 4) if hits else None,
            "tokens_read": sum(r["read"] for r in mine),
            "tokens_written": sum(r["written"] for r in mine),
            "calls_denied": sum(r["denied"] for r in mine),
        }
    # Decided beforehand: the verdict is about tasks that can be computed. Controls go apart.
    compute = {k: v["usd"] for k, v in table.items() if k not in CONTROLS}
    controls = {k: v["usd"] for k, v in table.items() if k in CONTROLS}
    cheaper = [b < a for a, b in compute.values() if a != b]
    wins, losses = sum(cheaper), len(cheaper) - sum(cheaper)
    worse = sum(p["A"]["right"] and not p["B"]["right"] for p in pairs.values())
    better = sum(p["B"]["right"] and not p["A"]["right"] for p in pairs.values())
    a, b = (sum(x[i] for x in compute.values()) for i in (0, 1))
    p = chance(wins, losses)
    return {
        "setting": rows[0]["setting"],
        "cases": table,
        "A_clean_client": total["A"],
        "B_savia2": total["B"],
        "savia2_cost_change": {"to_compute": change(compute), "controls": change(controls)},
        "savia2_cheaper_in": f"{wins} of {wins + losses} tasks that can be computed",
        "chance_alone": round(p, 3),
        "right_only_with_savia2": better,
        "right_only_without_it": worse,
        "verdict": verdict(a, b, p, worse, better),
    }


def change(group):
    a, b = (sum(x[i] for x in group.values()) for i in (0, 1))
    return f"{100 * (b - a) / a:+.0f} %" if a else None


def verdict(a, b, p, worse, better):
    if worse > better:
        return "Savia2 answers worse here. Its cost does not matter until that is fixed."
    if p > 0.05:
        return "Not conclusive: the difference could be chance. More cases would be needed."
    return (
        "Savia2 costs less in tasks that can be computed."
        if b < a
        else "Savia2 costs more in tasks that can be computed."
    )


def show(data):
    print(f"\n{'case':<15}{'right A/B':>11}{'read A':>11}{'read B':>11}{'USD A':>9}{'USD B':>9}")
    for name, t in data["cases"].items():
        mark = "*" if name in CONTROLS else ""
        hits = f"{t['right'][0]}/{t['right'][1]} of {t['pairs']}"
        cells = "".join(f"{x:>11.0f}" for x in t["read"]) + "".join(f"{x:>9.4f}" for x in t["usd"])
        print(f"{name + mark:<15}{hits:>11}{cells}")
    print("* control: nothing to compute\n")
    print(json.dumps({k: v for k, v in data.items() if k != "cases"}, indent=2))


def main():
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    p.add_argument("--budget", type=float, help="USD at list prices, for all the runs of this file")
    p.add_argument("--model", help="as the client names it. By default, the one it uses")
    p.add_argument("--repeat", type=int, default=2, choices=range(1, 11), metavar="1-10")
    p.add_argument("--cases", nargs="+", choices=list(CASES), metavar="CASE")
    p.add_argument(
        "--catalogue", help="copy of the Open Capability Catalog. By default, the one in use"
    )
    p.add_argument(
        "--output", default="savia2-trial.jsonl", help="results; an interrupted trial resumes"
    )
    p.add_argument("--plan", action="store_true", help="say what it would do, without spending")
    p.add_argument("--report", action="store_true", help="only read the results")
    p.add_argument("--yes", action="store_true", help="do not ask before spending")
    a = p.parse_args()
    path = Path(a.output).expanduser().resolve()
    if a.report:
        show(report(load(path)))
        return
    names = a.cases or list(CASES)
    print(
        f"{len(names)} cases × {a.repeat} × 2 = {len(names) * a.repeat * 2} sessions of your client."
    )
    print("Cases: " + ", ".join(n + "*" * (n in CONTROLS) for n in names) + ". * is a control.")
    print(
        "Made-up data in a temporary folder. The model may run without asking: "
        + ", ".join(PROGRAMS)
    )
    print("Those programs run with your user. For more isolation, launch it in a container.")
    if a.plan:
        return
    need(a.budget and 0 < a.budget <= 1000, "Set how much it may spend, for example --budget 5.")
    need(not os.environ.get("CLAUDECODE"), "Launch it from a terminal, outside a Claude session.")
    cli = shutil.which("claude")
    need(cli, "Claude Code is not in PATH.")
    if os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is set: this will be charged to that key.")
    print(
        f"It will spend up to about {a.budget:.2f} USD at list prices, or that part of your plan."
    )
    if not a.yes:
        need(sys.stdin.isatty(), "Add --yes to go on without a terminal.")
        need(input("Type yes to start: ").strip().lower() == "yes", "Nothing was spent.")
    rows = trial(a, cli, path)
    show(report(rows))
    print(f"\nResults in {path}")


if __name__ == "__main__":
    try:
        main()
    except (Stop, OSError, subprocess.SubprocessError) as e:
        sys.exit(str(e) if isinstance(e, Stop) else f"Local failure: {e}")
    except KeyboardInterrupt:
        sys.exit("\nInterrupted. Launch the same command to go on.")
