#!/usr/bin/env python3
"""Whether two references are the same under an explicit policy. It holds no rule of any origin.

Usage: compare_refs.py --settings=JSON LEFT RIGHT
The policy gives all of: "case" (ignore or exact), "ignore" (characters that do not count) and
"zeros" (count, or pad when leading zeros of a number do not count).
It prints same or different. Exit 2: the policy is not valid. Exit 3: it cannot decide this input.
"""

import json
import re
import sys


def policy(argument):
    try:
        found = json.loads(argument.removeprefix("--settings="))
        ok = (
            argument.startswith("--settings=")
            and set(found) == {"case", "ignore", "zeros"}
            and found["case"] in ("ignore", "exact")
            and type(found["ignore"]) is str
            and found["zeros"] in ("count", "pad")
        )
    except (ValueError, TypeError):
        ok = False
    if not ok:
        print("The policy is not valid.")
        sys.exit(2)
    return found


def plain(reference, rules):
    text = "".join(c for c in reference if c not in rules["ignore"])
    if rules["case"] == "ignore":
        text = text.casefold()
    if rules["zeros"] == "pad":
        text = re.sub(r"[0-9]+", lambda m: m[0].lstrip("0") or "0", text)
    return text


def main(args):
    rules = policy(args[0] if args else "")
    if len(args) != 3 or not all(plain(a, rules).strip() for a in args[1:]):
        print("Two references with something to compare are needed.")
        sys.exit(3)
    print("same" if plain(args[1], rules) == plain(args[2], rules) else "different")


main(sys.argv[1:])
