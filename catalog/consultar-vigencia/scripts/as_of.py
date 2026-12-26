"""Consulta local adaptada de Savia SE-366. Consulta temporal sobre una vista ya autorizada."""
from datetime import date, datetime
import json
import sys


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def day(raw):
    require(type(raw) is str and date.fromisoformat(raw).isoformat() == raw, "fecha no canónica")
    return raw


def select(view):
    require(type(view) is dict and set(view) == {"as_of", "facts"}, "vista no válida")
    target, rows = day(view["as_of"]), view["facts"]
    require(type(rows) is list and len(rows) <= 5000, "colección no válida")
    by_id, following = {}, {}
    for row in rows:
        require(type(row) is dict, "versión no válida")
        for key in ("fact_id", "subject", "predicate", "object", "asserted_at"):
            require(type(row.get(key)) is str and row[key].strip(), "falta un campo de versión")
        required = {"valid_from", "valid_to", "supersedes", "evidence"}
        allowed = required | {"fact_id","subject","predicate","object","asserted_at",
                              "source","origin","superseded_at"}
        require(required <= row.keys() <= allowed, "campos ajenos al perfil de lectura")
        require(isinstance(row["evidence"], list), "evidencia no válida")
        fid = row["fact_id"]
        require(fid not in by_id, "versión duplicada")
        by_id[fid] = row
        stamp = datetime.strptime(row["asserted_at"], "%Y-%m-%dT%H:%M:%SZ")
        require(stamp.isoformat()+"Z" == row["asserted_at"], "hora UTC no canónica")
        start = day(row["valid_from"])
        if row["valid_to"] is not None:
            require(start <= day(row["valid_to"]), "intervalo invertido")
    for fid, row in by_id.items():
        prev = row["supersedes"]
        if prev is None:
            continue
        require(isinstance(prev,str) and prev in by_id and prev not in following,
                "historial incompleto o bifurcación")
        old = by_id[prev]
        require(old["subject"] == row["subject"] and old["predicate"] == row["predicate"],
                "corrección de otra propiedad")
        require(old["asserted_at"] <= row["asserted_at"] and
                old.get("superseded_at", row["asserted_at"]) == row["asserted_at"],
                "sucesión incoherente")
        following[prev] = fid
    result, seen = [], set()
    for fid in by_id:
        if fid in following:
            continue
        require(by_id[fid].get("superseded_at") is None, "falta la corrección final")
        current, chosen = fid, None
        while current is not None:
            require(current not in seen, "ciclo detectado")
            seen.add(current)
            row = by_id[current]
            if chosen is None and row["asserted_at"][:10] <= target:
                chosen = row
            current = row["supersedes"]
        if chosen and chosen["valid_from"] <= target and (
                chosen["valid_to"] is None or target <= chosen["valid_to"]):
            # Minimizar la vista. Una corrección posterior no debe filtrarse al resultado.
            result.append({k:chosen[k] for k in ("fact_id","subject","predicate","object",
                                                 "valid_from","valid_to","asserted_at","evidence")})
    require(len(seen) == len(rows), "historial cíclico")
    return {"as_of":target, "facts":result}


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "clave JSON repetida")
    return dict(pairs)


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(1_000_001)
        require(len(raw) <= 1_000_000, "entrada demasiado grande")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        print(json.dumps(select(value), ensure_ascii=False, allow_nan=False))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        print('{"error":"vista_invalida"}',file=sys.stderr)
        sys.exit(2)
