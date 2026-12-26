#!/usr/bin/env python3
"""Línea de estado opcional para Claude Code. Sin registro ni dependencias."""

import json
import math
import sys


def pulse(data):
    window = data.get("context_window") or {}
    cost = data.get("cost") or {}

    def metric(d, key, fmt):
        value = d.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            return "?"
        return format(value, fmt)

    return (
        "Savia2 · contexto "
        + metric(window, "used_percentage", ".0f")
        + "% · entrada "
        + metric(window, "total_input_tokens", ".0f")
        + " · salida "
        + metric(window, "total_output_tokens", ".0f")
        + " · estimación USD "
        + metric(cost, "total_cost_usd", ".3f")
    )


if __name__ == "__main__":
    try:
        print(pulse(json.loads(sys.stdin.buffer.read(131072))))
    except (ValueError, TypeError, AttributeError, RecursionError, OverflowError):
        print("Savia2 · sin métricas")
