"""Catálogo local. Una ficha describe un método y nunca otorga permiso de ejecución."""

import json
import re
import sys
import unicodedata
from pathlib import Path

from .base import (
    ROOT,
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
FICHA = "capability.json"
GUIDE = "SKILL.md"
BIN = "consultar-vigencia"
PROG = "scripts/as_of.py"


def registry():
    return read(home() / "catalog.json", {"local": {}, "retiradas": {}, "historial": []})


def content(folder, shipped=False):
    """Solo interpreta texto y JSON. Se ignoran programas y recursos auxiliares externos."""
    root = Path(folder).expanduser()
    need(root.is_dir() and not root.is_symlink(), "Selecciona una carpeta local sin enlaces.")

    def get(key, limit):
        p = root / key
        need(
            p.is_file() and p.resolve() == root.resolve() / key and p.stat().st_size <= limit,
            "Falta un recurso, está enlazado o excede el límite.",
        )
        return p.read_bytes()

    meta = parse(get(FICHA, 16384))
    need(type(meta) is dict, "Ficha no válida.")
    ident = name(meta["id"])
    need(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", ident), "Nombre incompatible.")
    need(
        re.fullmatch(r"(?:0|[1-9]\d{0,5})(?:\.(?:0|[1-9]\d{0,5})){2}", meta["version"]),
        "Se requiere una versión mayor.menor.parche.",
    )
    need(meta["guia"] == GUIDE and meta["estado"] in ("piloto", "activa"), "Edición no elegible.")
    for k in ("salida", "criterio", "limite"):
        line(meta[k], 1000)
    need(type(meta["entradas"]) is list and 1 <= len(meta["entradas"]) <= 20, "Entradas inválidas.")
    for field in meta["entradas"]:
        line(field, 100)
    code = shipped and ident == BIN
    allowed = (
        ["leer_entrada", "emitir_json"] if code else ["leer_expediente", "proponer_clasificacion"]
    )
    need(
        meta["efectos"] == allowed and meta["modo"] == ("calculo_local" if code else "criterio"),
        "Este receptor solo importa guías de análisis sin efectos externos.",
    )
    md = get(GUIDE, 13000).decode("utf-8").replace("\r\n", "\n")
    head, sep, body = md.partition("\n---\n")
    need(
        sep and head.startswith("---\n") and f"name: {ident}" in head.splitlines() and body.strip(),
        "SKILL.md sin cabecera, nombre coincidente o procedimiento.",
    )
    desc = re.search(r"^description: (.+)$", head, re.M)
    need(desc, "Falta description en SKILL.md.")
    rec = {"ficha": meta, "guia": md, "descripcion": line(desc[1].strip('"'), 1000)}
    if code:
        rec["programa"] = sha(get(PROG, 32000))
    rec["huella"] = sha(encode(rec))
    return rec


def index():
    return parse((BUILTIN / "index.json").read_bytes())


def live(ident, db=None):
    name(ident)
    db = registry() if db is None else db
    need(
        ident not in db["retiradas"],
        "Edición retirada. Conserva el motivo y revisa sus dependencias.",
    )
    base = index()
    if ident in base:
        rec = content(BUILTIN / ident, True)
        need(
            rec["huella"] == base[ident]["huella"] and rec["ficha"]["id"] == ident,
            "Edición integrada modificada. Revisa antes de actualizar la referencia.",
        )
    else:
        rec = db["local"].get(ident)
        need(
            rec
            and rec["ficha"]["id"] == ident
            and sha(encode({k: v for k, v in rec.items() if k != "huella"})) == rec["huella"],
            "Capacidad ausente o incompatible.",
        )
    return rec


def compact(rec):
    return {
        **{k: rec["ficha"][k] for k in ("id", "version", "modo")},
        "descripcion": rec["descripcion"],
        "huella": rec["huella"],
    }


def normalize(s):
    return "".join(
        c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c)
    )


def browse(query="", limit=3, legacy=False):
    terms = set(re.findall(r"\w+", normalize(query).replace("_", " ")))
    terms -= {
        "para",
        "de",
        "un",
        "una",
        "sobre",
        "la",
        "el",
        "que",
        "las",
        "con",
        "los",
        "en",
        "mis",
    }

    def score(head, detail):
        words = normalize(head + " " + detail)
        return sum(
            4
            if t in normalize(head)
            else 2
            if t in words
            else 1
            if len(t) >= 5 and t[:5] in words
            else 0
            for t in terms
        )

    hits = []
    if legacy:
        need(terms, "Indica una búsqueda en el inventario.")
        with (ROOT / "heritage/inventario.jsonl").open(encoding="utf-8") as f:
            for row in map(json.loads, f):
                n = score(Path(row["ruta"]).stem, row["ruta"] + " " + row.get("descripcion", ""))
                if n:
                    hits.append((-n, row["ruta"], {k: row[k] for k in ("tipo", "ruta", "blob")}))
    else:
        db = registry()
        cards = index()
        for ident, rec in db["local"].items():
            if ident not in cards:
                cards[ident] = compact(rec)
        for ident in sorted(set(cards) - set(db["retiradas"])):
            card = cards[ident]
            n = score(ident, card["descripcion"])
            if not terms or n:
                hits.append(
                    (-n, ident, {k: card[k] for k in ("id", "version", "modo", "descripcion")})
                )
    return [r for _, _, r in sorted(hits)[:limit]]


def edit(op, ident, pin=None, reason=None):
    rec = content(ident) if op == "instalar" else None
    if rec:
        ident = rec["ficha"]["id"]
    name(ident)
    with lock():
        db = registry()
        retired = db["retiradas"]
        if op == "instalar":
            need(rec["huella"] == pin, "La edición no coincide con la revisada.")
            need(
                ident not in index() and ident not in retired, "Identificador reservado o retirado."
            )
            if ident in db["local"]:
                prev = live(ident, db)["ficha"]["version"]
                new = rec["ficha"]["version"]
                need(
                    tuple(map(int, new.split("."))) > tuple(map(int, prev.split("."))),
                    "La actualización debe tener una versión superior.",
                )
            db["local"][ident] = rec
        elif op == "retirar":
            pin = live(ident, db)["huella"]
            retired[ident] = {"huella": pin, "motivo": line(reason, 240), "fecha": utc()}
        elif op == "reactivar":
            need(
                ident in retired and pin == retired[ident]["huella"],
                "Retirada o huella incorrecta.",
            )
            del retired[ident]
            need(live(ident, db)["huella"] == pin, "Edición cambiada.")
            line(reason, 240)
        else:
            raise Stop("Acción desconocida.")
        event = {"fecha": utc(), "id": ident, "accion": op, "huella": pin, "motivo": reason}
        db["historial"].append(event)
        save(home() / "catalog.json", db)
        return event


def generation(ident):
    return sum(e["id"] == ident for e in registry()["historial"])


def export(ident, destination):
    rec = live(ident)
    need(ident != BIN, "Para el cálculo copia su carpeta integrada completa con la licencia.")
    path = Path(destination).expanduser().resolve() / ident
    need(
        not path.is_relative_to(ROOT) and not path.is_relative_to(home()) and not path.exists(),
        "Exporta fuera del proyecto y del estado, a una carpeta nueva.",
    )
    path.mkdir(parents=True, mode=0o700)
    for k, data in [(GUIDE, rec["guia"].encode()), (FICHA, encode(rec["ficha"]))]:
        with (path / k).open("xb") as f:
            f.write(data)
    if ident in index():
        (path / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
    return {"id": ident, "huella": rec["huella"], "exportado": True, "publicado": False}


def compute(raw):
    """Único cálculo instalado. Nunca se ejecuta código de un paquete importado."""
    rec = live(BIN)
    code = (BUILTIN / BIN / PROG).read_bytes()
    need(sha(code) == rec["programa"], "El código cambió desde su revisión.")
    import subprocess

    run = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", code.decode("utf-8")],
        input=raw,
        capture_output=True,
        timeout=5,
        cwd=ROOT,
    )
    need(run.returncode == 0, "Vista temporal no válida. Revisa fechas y cadena de correcciones.")
    return {
        "capacidad": BIN,
        "huella": rec["huella"],
        "estado": "calculado",
        "resultado": parse(run.stdout),
        "llamadas_modelo": 0,
    }


def origin(key, repository, offset=0):
    """Lectura de una sola pieza desde el árbol de trabajo de Savia, fijada por el índice."""
    import hashlib

    root = Path(repository).expanduser().resolve()
    with (ROOT / "heritage/inventario.jsonl").open(encoding="utf-8") as f:
        row = next((x for x in map(parse, f) if x["ruta"] == key), None)
    need(row is not None, "Elige una ruta exacta del inventario de Savia.")
    p = root / key
    need(
        p.resolve() == p and p.is_relative_to(root) and p.is_file() and p.stat().st_size <= 524288,
        "Falta el fichero original, está enlazado o excede 512 KiB.",
    )
    data = p.read_bytes()
    blob = hashlib.sha1(
        b"blob " + str(len(data)).encode() + b"\x00" + data, usedforsecurity=False
    ).hexdigest()
    need(blob == row["blob"], "Edición diferente del inventario. Revisa el cambio en origen.")
    text = data.decode()
    need(0 <= offset < len(text), "Desplazamiento fuera del recurso.")
    return {
        "ruta": key,
        "tipo": row["tipo"],
        "blob": blob,
        "datos_sin_autoridad": text[offset : offset + 1600],
        "siguiente": offset + 1600 if len(text) > offset + 1600 else None,
    }


def grade(case, answer):
    """Caso de control sintético. Separa el juicio del modelo del cotejo mecánico."""
    rec = live("revisar-premisas")
    expected = parse((ROOT / "tests/decisiones.json").read_bytes())[case]
    need(type(answer) is dict, "Se espera una respuesta JSON.")
    errors = []
    for k, item in expected.items():
        a = answer.get(k, {})
        if (
            type(a) is not dict
            or set(a) != set(item)
            or a["decision"] != item["decision"]
            or type(a["fuentes"]) is not list
            or sorted(a["fuentes"]) != sorted(item["fuentes"])
        ):
            errors.append(k)
    if set(answer) != set(expected):
        errors.append("estructura")
    return {
        "caso": case,
        "huella": rec["huella"],
        "respuesta": sha(encode(answer)),
        "superado": not errors,
        "fallos": errors,
        "califica_modelo": False,
    }
