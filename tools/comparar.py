#!/usr/bin/env python3
"""Comparación descriptiva de pares completos. Cada fila incluye todos los intentos y la revisión."""

import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from s2.base import Stop, need, parse, stdin

METRICS = (
    "tokens_entrada",
    "tokens_salida",
    "minutos_persona",
    "turnos",
    "acciones",
    "reintentos",
    "usd",
)
CONTROL = ("caso", "modelo", "condiciones")


def compare(rows):
    need(type(rows) is list and 0 < len(rows) <= 2000, "Faltan pares o son demasiados.")
    groups = {}
    for row in rows:
        need(
            type(row) is dict and all(isinstance(row[k], str) and row[k].strip() for k in CONTROL),
            "Indica caso, modelo y condiciones por pareja.",
        )
        key = tuple(row[k] for k in CONTROL)
        group = groups.setdefault(key, {})
        v = row["variante"]
        need(
            v in ("A", "B") and v not in group and type(row["verificada"]) is bool,
            "Variante A o B ausente o repetida, o falta el juicio verificado.",
        )
        for k in METRICS:
            n = row.get(k)
            need(
                n is None or (type(n) in (float, int) and math.isfinite(n) and 0 <= n < 10**13),
                "Medida fuera de rango.",
            )
        group[v] = row
    need(
        all(set(g) == {"A", "B"} for g in groups.values()),
        "Falta una variante bajo las mismas condiciones.",
    )
    result = {
        "pares": len(groups),
        "regresiones": sum(
            g["A"]["verificada"] and not g["B"]["verificada"] for g in groups.values()
        ),
    }
    for v in ("A", "B"):
        data = [g[v] for g in groups.values()]
        points = sum(r["verificada"] for r in data)

        def per_result(k):
            if not points or any(r.get(k) is None for r in data):
                return None
            return round(math.fsum(r[k] for r in data) / points, 6)

        result[v] = {
            "verificadas": points,
            "por_resultado_verificado": {k: per_result(k) for k in METRICS},
        }
    result["diferencia_B_menos_A"] = {}
    for k in METRICS:
        a, b = [result[v]["por_resultado_verificado"][k] for v in ("A", "B")]
        result["diferencia_B_menos_A"][k] = None if a is None or b is None else round(b - a, 6)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(compare(parse(stdin(2_000_000))), ensure_ascii=False, allow_nan=False))
    except (Stop, ValueError, TypeError, KeyError, OverflowError, RecursionError) as e:
        print(
            str(e) if isinstance(e, Stop) else "Revisa los registros del ensayo.", file=sys.stderr
        )
        sys.exit(2)
