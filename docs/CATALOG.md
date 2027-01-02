# The Open Capability Catalog in Savia2

The [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog) holds more than 11,000 methods, including the commands, skills and agents of Savia. Savia2 finds one, loads it and ties each mandate to the exact text it used. [How it stays up to date](EVOLUTION.md).

## Add it

`./savia setup` does it. By hand:

```bash
./savia component use catalog               # an edition kept by Savia2, about 120 MB
./savia component use catalog --repo PATH   # or a clone of yours
```

**It is a decision of trust.** Savia2 runs the catalogue's client with your user. You also accept the external sources it has approved in `sources/approved.json`: their text is downloaded when a method is loaded. Add `--offline` to hide them and use only the methods written there and Savia's.

## Use

| Command | Result |
|---|---|
| `cap search "TASK" [--said "THEIR WORDS"] [--limit N]` | Local methods first, then the catalogue. Five by default |
| `cap map [WHERE]` | Domains; then `software`, `software/review` or one Capability |
| `cap plan GOAL --job "field: job" --done-when "…"` | Candidates for one to four jobs, and the jobs left without one. It activates nothing. [More](TOOLS.md#see-what-a-goal-could-use) |
| `cap choose PLAN JOB ID`, `cap check PLAN`, `cap outcome PLAN RESULT` or `ID=RESULT …` | Choose a candidate or `none` with your yes, see the finish line and note how it went. [More](TOOLS.md#choose-check-and-note-how-it-went) |
| `cap show ID [--arguments TEXT]` | One method, with your `experience` of it. Accepts former Savia names, such as `/sprint-status` |
| `task create ID GOAL --criterion …` | A mandate with that method |
| `cap retire ID --reason …` | Stop using it here. The catalogue does not change |
| `tools catalog`, `call catalog TOOL` | Everything else the current edition offers. `call` refuses its `evolve`, and asks for `--write` for a tool that declares that it writes, as `load_capability` does since the catalogue of 29 December 2026 |

Name the task as a specialist would, in English: “debug intermittent error” works better than “the page dies on Mondays”. Whatever language the person speaks, the task is translated first and their own words go in `--said`: together they find more. If a search arrives in another language, the answer asks to translate it. If the answer is `Weak match`, look at the map.

## What is guaranteed

- **A method grants no permission.** Its text is labelled as data without authority, and the mandate states the effect allowed. This guides the model; the permissions of your client are what stop an action.
- **A mandate keeps its method.** It stores a private copy of the text and its digest. A better edition does not break work in progress. A method that is withdrawn, retired or altered does stop it.
- **Experience returns.** Each review proposes its outcome. Once you approve it, it goes to memory, and `cap show` brings the last three back. From another project you only see whether it passed or failed.
- **Your environment stays home.** The client receives your paths, language, proxy and certificates. For the variables a method declares, it is told only whether they exist.

## Limits

- A digest proves which text was used, not that it is good or safe. No Capability in the catalogue has acquisition evidence yet.
- To load a Savia method, the catalogue's client prepares its workspace in `~/.capability-catalog/savia`, shared with your other harnesses. Set `SAVIA_WORKSPACE` to move it.
- Some instructions of Savia are in Spanish, although their cards are in English.
- Executable guardrails are not loaded as methods. Use the catalogue's `guard` command or your client's permissions.
- An imported local method hides one of the catalogue with the same identifier.
