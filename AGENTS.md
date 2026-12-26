# Savia2 in other clients

Read the instructions in CLAUDE.md once. Only Claude Code asks on its own before `tool keep`, `tool recover --digest` and `tool use --write`: in other clients, ask the person yourself. Other clients may not run the session hook, so begin with `./savia start`. Ask the person's decisions with your client's interactive questions, or with numbered options if it has none. Replace Agent with your client's way of delegating, or hand the package to a clean authorised session. Keep the same limits of authority and data. Do not launch another client without permission.

To change this repository, run `python3 -B -m unittest discover -s tests` and `ruff check . && ruff format --check .` before finishing. Do not edit `vendor/`. Everything Savia2 needs from the catalogue and from Cortex is in `s2/contracts.py`: do not depend on anything else of theirs. After changing a built-in Capability and reviewing the difference, run `python3 -B -m s2.catalog --reviewed`.
