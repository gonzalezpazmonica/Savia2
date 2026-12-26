"""The cheapest way to solve an intention, found without a model.

From what costs least to what costs most: what is known, your tools, the tasks of the project,
the programs of this computer, a new tool, and only then a model with a method.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

from . import catalog, kept, memory, projects
from .base import Stop, line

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
    "show tell task project repository repo run execute launch use per please".split()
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


def fit(asked, title, detail):
    """How well something answers. Zero if it misses more than half of what was asked."""
    head, rest = terms(title), terms(detail)
    hits = len(asked & (head | rest))
    return 0 if 2 * hits < len(asked) else hits + len(asked & head) / 2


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


def own(asked, project):
    """Your tools and the tasks of the project, best first."""
    rows = []
    for rec in kept.table(project).values():
        score = fit(asked, rec["name"], rec["does"])
        if score:
            rows.append((score + 2, {"run": kept.usage(rec), "does": rec["does"]}))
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


def quietly(work, *args):
    try:
        return work(*args)
    except (Stop, OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def known(intent):
    found = quietly(memory.recall, intent, 3) or {}
    rows = found.get("notes", []) if found.get("matched") else []
    return [{"id": n["id"], "text": n["text"][:200]} for n in rows if "[tool:" not in n["text"]][:3]


def how(intent):
    """Every way in reach, cheapest first. No model takes part."""
    intent = line(intent, 300)
    asked, project = terms(intent), projects.active()
    out = {"known": known(intent)}
    out["tools"] = own(asked, project)[:4]
    if not out["tools"]:
        away = quietly(kept.elsewhere, project) or {}
        out["recover"] = [
            {"run": f"./savia tool recover {k}", "does": v}
            for k, v in away.items()
            if fit(asked, k, v)
        ][:3]
    out["programs"] = programs(asked)[:3]
    if not (out["tools"] or out.get("recover") or out["programs"]):
        found = quietly(catalog.search, intent, 3) or {}
        out["methods"] = [
            {"id": h["id"], "description": h["description"][:120]} for h in found.get("results", [])
        ]
    out["next"] = advice(out)
    return {k: v for k, v in out.items() if v}


def advice(out):
    if out["tools"]:
        return "Use the first that fits."
    if out.get("recover"):
        return "Review it and recover it."
    if out["programs"]:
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
