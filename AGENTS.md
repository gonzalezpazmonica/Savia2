# Savia2 in other clients

Read the instructions in CLAUDE.md once. Only Claude Code asks on its own before `tool keep`, `tool recover --digest`, `tool bring --digest` and `tool use --write`: in other clients, ask the person yourself. The same goes for pushing, merging, publishing and deleting, and for reducing long outputs with `./savia brief`: there, no rule or hook does it for you. Other clients may not run the session hook, so begin with `./savia start`. Ask the person's decisions with your client's interactive questions, or with numbered options if it has none.

Savia2 saves nothing on its own. Propose what is decided, corrected or learned, one fact per note, and ask for up to four together when it does not cut the work. Without interactive questions, write for each one its exact text and these options, in the person's language, and wait:

1. ✓ Save
2. ✎ Change
3. ✗ Do not save

No answer is not a yes. Run `memory approve` only for the ones they chose to save. Here no program checks it: the note and the output say that the yes is declared by the assistant.

Replace Agent with your client's way of delegating, or hand the package to a clean authorised session. Keep the same limits of authority and data. Do not launch another client without permission.

To change this repository, run `python3 -B -m unittest discover -s tests` and `ruff check . && ruff format --check .` before finishing. Do not edit `vendor/`. Everything Savia2 needs from the catalogue and from Cortex is in `s2/contracts.py`: do not depend on anything else of theirs. After changing a built-in Capability and reviewing the difference, run `python3 -B -m s2.catalog --reviewed`.
