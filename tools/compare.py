#!/usr/bin/env python3
"""Descriptive comparison of complete pairs. Each row includes every attempt and the review."""

import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from s2.base import Stop, need, parse, stdin

METRICS = (
    "input_tokens",
    "output_tokens",
    "human_minutes",
    "turns",
    "actions",
    "retries",
    "usd",
)
CONTROL = ("case", "model", "conditions")


def compare(rows):
    need(type(rows) is list and 0 < len(rows) <= 2000, "Pairs are missing or too many.")
    groups = {}
    for row in rows:
        need(
            type(row) is dict and all(isinstance(row[k], str) and row[k].strip() for k in CONTROL),
            "Give case, model and conditions for each pair.",
        )
        key = tuple(row[k] for k in CONTROL)
        group = groups.setdefault(key, {})
        v = row["variant"]
        need(
            v in ("A", "B") and v not in group and type(row["verified"]) is bool,
            "Variant A or B is missing or repeated, or the verified verdict is missing.",
        )
        for k in METRICS:
            n = row.get(k)
            need(
                n is None or (type(n) in (float, int) and math.isfinite(n) and 0 <= n < 10**13),
                "Measurement out of range.",
            )
        group[v] = row
    need(
        all(set(g) == {"A", "B"} for g in groups.values()),
        "A variant is missing under the same conditions.",
    )
    result = {
        "pairs": len(groups),
        "regressions": sum(g["A"]["verified"] and not g["B"]["verified"] for g in groups.values()),
    }
    for v in ("A", "B"):
        data = [g[v] for g in groups.values()]
        points = sum(r["verified"] for r in data)

        def per_result(k):
            if not points or any(r.get(k) is None for r in data):
                return None
            return round(math.fsum(r[k] for r in data) / points, 6)

        result[v] = {
            "verified": points,
            "per_verified_result": {k: per_result(k) for k in METRICS},
        }
    result["difference_B_minus_A"] = {}
    for k in METRICS:
        a, b = [result[v]["per_verified_result"][k] for v in ("A", "B")]
        result["difference_B_minus_A"][k] = None if a is None or b is None else round(b - a, 6)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(compare(parse(stdin(2_000_000))), ensure_ascii=False, allow_nan=False))
    except (Stop, ValueError, TypeError, KeyError, OverflowError, RecursionError) as e:
        print(str(e) if isinstance(e, Stop) else "Check the records of the trial.", file=sys.stderr)
        sys.exit(2)
