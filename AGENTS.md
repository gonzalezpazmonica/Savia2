# Savia2 in other clients

Read the instructions in CLAUDE.md once. Replace Agent with your client's way of delegating, or hand the package to a clean authorised session. Keep the same limits of authority and data. Do not launch another client without permission. Use `./savia start` for the state and `./savia --help` to discover operations.

To change this repository, run `python3 -B -m unittest discover -s tests` and `ruff check . && ruff format --check .` before finishing. Do not edit `vendor/`. After changing a built-in Capability and reviewing the difference, run `python3 -B -m s2.catalog --reviewed`.
