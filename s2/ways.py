"""The cheapest way to solve an intention, found without a model.

From what costs least to what costs most: what is known, your tools, the tasks of the project,
the programs of this computer, a new tool, and only then a model with a method.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

from . import basis, catalog, kept, memory, projects, variants
from .base import Stop, line
from .recall import note_class

# Program, what it solves and how it is usually called. Only those installed are offered.
PROGRAMS = """
rg|search find text pattern string word usage in files code|rg -n 'TEXT' PATH
grep|search find text pattern string word usage in files code|grep -rn 'TEXT' PATH
fd|find locate list files folders by name extension size date|fd PATTERN PATH
find|find locate list files folders by name extension size date|find PATH -name 'PATTERN'
jq|read filter extract transform query convert json|jq 'FILTER' FILE
yq|read filter extract transform query convert yaml|yq 'FILTER' FILE
sqlite3|query join group sum filter csv table database sql|sqlite3 :memory: -cmd '.mode csv' '.import FILE t' 'SELECT …'
git|history who change diff author blame commit branch version file between|git log -S'TEXT' --oneline -- PATH
diff|compare difference two files folders|diff -ru A B
sort|sort unique duplicate count lines|sort FILE | uniq -c | sort -rn
wc|count lines words characters size of file|wc -l FILES
tokei|count lines code per language|tokei PATH
cloc|count lines code per language|cloc PATH
awk|sum average group column text table|awk -F, '{s[$1]+=$2} END {for (k in s) print k, s[k]}' FILE
sed|replace rename substitute text pattern in files|sed 's/OLD/NEW/g' FILE
ast-grep|search replace refactor code structure syntax pattern|ast-grep -p 'PATTERN' PATH
curl|download request check http url api endpoint status|curl -sS -w '%{http_code}' URL
pandoc|convert document markdown word docx html|pandoc IN -o OUT
pdftotext|extract read text from pdf|pdftotext -layout FILE -
tesseract|extract read text from image scan ocr|tesseract IMAGE - -l LANG
magick|convert resize crop image format|magick IN -resize 50% OUT
ffmpeg|convert cut extract video audio format|ffmpeg -i IN OUT
shellcheck|lint check errors shell bash script|shellcheck FILE
ruff|lint format check style python code|ruff check PATH
trivy|scan vulnerability dependency container image secret|trivy fs PATH
gitleaks|scan find leaked secret credential repository|gitleaks detect -s PATH
gh|list read github pull request issue release check run|gh pr list
az|list read azure devops pipeline resource|az --help
kubectl|list read kubernetes pod log deployment|kubectl get pods
docker|list build run container image log|docker ps
openssl|hash digest certificate expiry encode|openssl x509 -enddate -noout -in FILE
sha256sum|hash digest checksum verify file|sha256sum FILE
date|date difference day week timestamp convert|date -d 'WHEN' +%F
python3|query join group sum average filter csv table data|python3 -c 'import csv, sqlite3, sys; …'
python3|calculate compute statistic number formula|python3 -c 'print(…)'
"""

# File that marks a kind of project, and what can be asked of it.
USUAL = {
    "*.sln": {"build": "dotnet build", "test": "dotnet test", "format": "dotnet format"},
    "*.slnx": {"build": "dotnet build", "test": "dotnet test", "format": "dotnet format"},
    "Cargo.toml": {"build": "cargo build", "test": "cargo test", "lint": "cargo clippy"},
    "go.mod": {"build": "go build ./...", "test": "go test ./...", "lint": "go vet ./..."},
    "pom.xml": {"build": "mvn -q package", "test": "mvn -q test"},
    "build.gradle*": {"build": "./gradlew build", "test": "./gradlew test"},
    "pytest.ini": {"test": "python3 -m pytest -q"},
    "ruff.toml": {"lint": "ruff check .", "format": "ruff format ."},
}
STOP = set(
    "a an and are as at be by can do does for from get give has have how i if in into is it its "
    "me my of on one or our out should so some that the their them then there these this "
    "to up us want was we what when where which who will with you your all each every need make "
    "show tell task project repository repo run execute launch use per please de la el los las un una unos unas por en que con para del y mi su al lo se es hay".split()
)


def terms(text):
    """Words without endings, so that counting, counts and count are the same."""
    out = set()
    for w in catalog.words(text) - STOP:
        for end in ("ing", "ed", "e"):
            if len(w) > len(end) + 3 and w.endswith(end):
                w = w[: -len(end)]
                break
        out.add(re.sub(r"(.)\1$", r"\1", w))
    return out


def fit(asked, title, detail, strict=False):
    """How well something answers. Zero if it misses more than half of what was asked, or half."""
    head, rest = terms(title), terms(detail)
    hits = len(asked & (head | rest))
    return 0 if 2 * hits < len(asked) + strict else hits + len(asked & head) / 2


def small(path):
    try:
        if path.is_file() and path.stat().st_size <= 1 << 20:
            return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    return ""


def tasks_of(repo):
    """Tasks a repository declares, read as data. Nothing runs here."""
    found = {}
    for pattern, usual in USUAL.items():
        if next(repo.glob(pattern), None):
            for title, command in usual.items():
                found.setdefault(title, (command, ""))
    text = small(repo / "package.json")
    if text:
        try:
            scripts = json.loads(text).get("scripts") or {}
            pm = next(
                (m for f, m in LOCKS.items() if (repo / f).exists()),
                "npm",
            )
            for title, body in scripts.items():
                if type(body) is str and re.fullmatch(r"[\w.:-]+", title):
                    found[title] = (f"{pm} run {title}", body)
        except (ValueError, AttributeError, RecursionError):
            pass
    for file, tool in (("Makefile", "make"), ("justfile", "just")):
        for row in small(repo / file).splitlines():
            m = re.match(r"([A-Za-z][\w.-]*)[^:=#]*:(?!=)[^#]*(?:#+\s*(.*))?$", row)
            if m:
                found[m[1]] = (f"{tool} {m[1]}", m[2] or "")
    for file in sorted((repo / "scripts").glob("*"))[:60]:
        if file.suffix in (".sh", ".py", ".mjs", ".js", ".ps1") and file.is_file():
            about = next(
                (r.strip('#/" ') for r in small(file).splitlines()[1:6] if r.strip('#/" ')), ""
            )
            if re.fullmatch(r"[\w.-]+", file.name):
                found.setdefault(file.stem, (f"scripts/{file.name}", about))
    return found


LOCKS = {"pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lockb": "bun", "bun.lock": "bun"}


def offer(card):
    return {"run": kept.bringing(card), "does": card["purpose"].split(". ")[0][:160]}


def fitness(asked, card):
    """In any of the languages the catalogue describes it."""
    texts = [card, *(card.get("locales") or {}).values()]
    return max(fit(asked, card["id"] + " " + t["name"], t["purpose"], True) for t in texts)


def offers(asked, catalogue, mine):
    """Tools of the catalogue that you have not brought yet, best first. Only those near the best."""
    rows = [(fitness(asked, c), offer(c)) for i, c in catalogue.items() if i not in mine]
    best = max((s for s, _ in rows), default=0)
    return [r for s, r in sorted(rows, key=lambda x: -x[0]) if s and s >= 0.75 * best]


def own(asked, project, catalogue=None):
    """Your tools and the tasks of the project, best first."""
    rows = []
    for rec in kept.table(project).values():
        score, now = fit(asked, rec["name"], rec["does"]), {}
        if rec.get("origin") and catalogue is not None:
            now = kept.news(rec, catalogue)
            card = catalogue.get(rec["origin"]["id"])
            score = fitness(asked, card) if card else 0
        if score:
            rows.append((score + 2, {"run": kept.usage(rec), "does": rec["does"], **now}))
    repos = projects.table()[project]["repos"] if project else []
    for repo in map(Path, repos):
        for title, (command, about) in tasks_of(repo).items():
            score = fit(asked, title, about)
            if score:
                row = {"run": command, "in": str(repo)}
                rows.append((score, {**row, "does": about[:120]} if about else row))
    return [r for _, r in sorted(rows, key=lambda x: -x[0])]


def programs(asked):
    rows = []
    for row in PROGRAMS.strip().splitlines():
        exe, does, example = row.split("|", 2)
        score = fit(asked, exe, does)
        if score and shutil.which(exe):
            rows.append((score, {"run": example, "with": exe}))
    return [r for _, r in sorted(rows, key=lambda x: -x[0])]


def attempt(unread, name, work, *args):
    """What `work` gives. If it fails, None, and `unread` says what could not be read."""
    try:
        return work(*args)
    except Stop as e:
        unread[name] = str(e)
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        # Their words may hold a path or a command line of this computer.
        unread[name] = "Unavailable."
    return None


# Notes of tools and of variants are only taken through their own checks.
MARKED = re.compile(r"\[(tool|variant):")


def known(intent, said, unread):
    """What the memory knows of the intent or, failing that, of the words of the person, and what
    is still open about that. Without a context packet, criteria first.
    """
    found = {}
    for asked in filter(None, (intent, said)):
        answer = attempt(unread, "memory", memory.recall, asked, 3) or {}
        if answer.get("matched"):
            found = answer
            break
        found = found or answer
    rows = found.get("notes", []) if found.get("matched") else []
    rows = [n for n in rows if not MARKED.search(n["text"])]
    if "context" not in found:
        rows = sorted(rows, key=lambda n: note_class(n) not in basis.CRITERIA)[:3]
        basis.noted(rows)
        return [{"id": n["id"], "text": n["text"][:200]} for n in rows], None
    out = []
    for c in found.get("claims", []):
        sources = [s["id"] for origin in c["supported_by"] for s in origin["notes"]]
        row = {"id": c["id"], "text": c["claim"][:200], "supported_by": sources}
        if c.get("depends_on"):
            row["depends_on"] = [d["id"] for d in c["depends_on"]]
        if c.get("disputed_by"):
            row["disputed_by"] = c["disputed_by"]
        out.append(row)
    # All that the packet gave, and the first that only the words or the start brought.
    packet = [n for n in rows if "found_by" not in n]
    told = packet + [n for n in rows if n.get("found_by") == "search"][:3]
    waiting = [
        p
        for p in found.get("pending", [])
        if p.get("text") and found.get("matched") and not MARKED.search(p["text"])
    ]
    # What is shown counts as read.
    basis.consulted({**found, "notes": told, "pending": waiting})
    for n in told:
        out.append({"id": n["id"], "text": n["text"][:200]})
    for p in waiting:
        out.append({"id": p["id"], "text": p["text"][:200], "status": p["status"]})
    return out, unsettled(found)


def unsettled(found):
    """The state of the context when it is not sufficient: every objection in force with what it
    disputes, whether or not its words fitted, and the claims that lack support.
    """
    state, reasons = found["context"]["state"], found["context"]["reasons"]
    if state == "sufficient" or reasons == ["nothing_relevant"]:
        return None
    against = [
        {"id": o["id"], "disputes": o["disputes"], "text": o["text"][:200]}
        for o in found.get("objections", [])
    ]
    against += [
        {"id": o["objection"], "disputes": o["disputes"]}
        for o in found.get("disputes_left_out", [])
    ]
    for o in against:
        o["signal"] = (
            f"There is an objection in force ({o['id']}) about {', '.join(o['disputes'])}. "
            f"./savia memory read {o['id']}"
        )
    told = {
        "state": state,
        "reasons": reasons,
        "objections": against,
        "unsupported": [g["id"] for g in found.get("gaps", [])],
        "conflicts": [
            {"id": x["id"], "conflict": x["conflict"]}
            for k in ("claims", "notes", "objections")
            for x in found.get(k, [])
            if x.get("conflict")
        ],
    }
    return {k: v for k, v in told.items() if v}


def how(intent, said=None, scope=()):
    """Every way in reach, cheapest first. No model takes part.

    With its scope declared, INTENT names a task and only an approved variant of that exact scope
    serves it: anything else goes to review.
    """
    intent = line(intent, 300)
    if scope:
        return variants.choose(intent, variants.pairs(scope))
    asked, project = terms(intent), projects.active()
    unread = {}
    rows, open_ = known(intent, said, unread)
    out = {"known": rows, "unsettled": open_}
    catalogue = kept.offered()
    out["tools"] = own(asked, project, catalogue)[:4]
    if not out["tools"]:
        away = attempt(unread, "tools", kept.elsewhere, project) or {}
        out["recover"] = [
            {"run": f"./savia tool recover {k}", "does": v}
            for k, v in away.items()
            if fit(asked, k, v)
        ][:3]
        out["catalogue"] = offers(asked, catalogue or {}, kept.table(project))[:2]
    out["programs"] = programs(asked)[:3]
    if not any(out.get(k) for k in ("tools", "recover", "catalogue", "programs")):
        # Search by meaning takes longer, so it is the last thing tried.
        answer = attempt(unread, "catalogue", catalog.search, intent, 3, said) or {}
        found = answer.get("results", [])
        out["translate"] = answer.get("hint") == catalog.TRANSLATE and catalog.TRANSLATE
        close = [h["id"] for h in found if h["id"] in (catalogue or {})]
        out["catalogue"] = [offer(catalogue[i]) for i in close]
        out["methods"] = [
            {"id": h["id"], "description": h["description"][:120]}
            for h in found
            if h["id"] not in close
        ]
    out["unread"] = unread
    out["next"] = advice(out)
    if unread:
        out["next"] += f" The {' and the '.join(unread)} could not be read: see unread."
    if open_:
        out["next"] += " What is known is not settled: see unsettled before relying on it."
    return {k: v for k, v in out.items() if v}


def advice(out):
    if out["tools"]:
        return "Use the first that fits."
    if out.get("recover"):
        return "Review it and recover it."
    if out.get("catalogue"):
        return "Bring the one that fits, approved once, or combine programs."
    if out.get("programs"):
        return "Combine them. Keep the script if it will be needed again."
    if out["known"]:
        return "See whether what is known already answers."
    if out.get("methods"):
        return (
            "No tool. If it can be computed, write a script; if it needs judgement, use a method."
        )
    return "No tool or method. If it can be computed, write a script and keep it."


def before_a_model(goal, project):
    """The tools that a model would be paid to imitate."""
    return own(terms(goal), project)[:2]
