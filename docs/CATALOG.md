# The Open Capability Catalog in Savia2

The [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog) holds more than 4,000 methods, including every command, skill and agent of Savia. Savia2 finds one, loads it and ties mandates to its exact edition. The catalogue stays in its own clone.

## Connect

```bash
./savia catalog connect --clone         # download it to ~/open-capability-catalog
./savia catalog connect --repo PATH     # or use a clone you have
./savia catalog connect                 # or look for one in the usual places
```

The usual places are `$SAVIA2_CATALOG` or, without that variable, `open-capability-catalog` next to this folder or in your home, and `~/capability-catalog`.

**Connecting is a decision of trust.** From then on Savia2 runs that clone's client, `tools/capabilities.py`, with your user. It records the digest of the client's code, and if the code changes it stops until you connect again.

Add `--offline` to use only what the clone contains: the methods written there and Savia's. The rest, from external repositories, are hidden because loading one downloads it from GitHub. Without that option you accept the sources that the catalogue has approved in `sources/approved.json`.

## Use

| Command | Result |
|---|---|
| `cap search "TASK" [--limit N]` | Local methods first, then the catalogue. Five by default |
| `cap map [WHERE]` | Domains; then `software`, `software/review` or one Capability |
| `cap show ID [--arguments TEXT]` | One method. Accepts former Savia names, such as `/sprint-status`. Up to 12,000 characters at a time |
| `task create ID GOAL --criterion …` | A mandate with that method |
| `cap retire ID --reason …` | Stop using it here. The catalogue does not change |
| `catalog update` | Fast-forward the clone, then list what changed and the tasks affected |

Name the task as a specialist would, in English: “debug intermittent error” works better than “the page dies on Mondays”. The catalogue compares words. If it answers `Weak match`, look at the map.

## What is guaranteed

- **A method grants no permission.** Its text reaches the model labelled as data without authority, and the mandate states the effect allowed. This guides the model; the permissions of your client are what stop an action.
- **A mandate knows its method.** It keeps the digest of the declaration and the files, and a private copy of the text delivered. If either changes, or you retire the method, the mandate is blocked.
- **Your environment stays home.** The client receives your paths, language, proxy and certificates. For the variables a method declares, it is told only whether they exist, never their value.
- **Nothing is called at start-up.** `./savia start` reads the recorded connection. Search takes about half a second and uses no model.

## Limits

- The digest proves which text was used. It does not prove that the text is good or safe. No Capability in the catalogue has acquisition evidence yet.
- To load a Savia method, the catalogue's client prepares its workspace in `~/.capability-catalog/savia`, shared with your other harnesses. It holds scripts, memory and profiles, outside Savia2's private state. Set `SAVIA_WORKSPACE` to move it.
- Some instructions of Savia are in Spanish, although their cards are in English.
- Executable guardrails are not loaded as methods. Use the catalogue's `guard` command or your client's permissions.
- An imported local method hides a method of the catalogue with the same identifier.

## Why not its MCP server

The catalogue also offers an MCP server through `connect claude`. Both can live together. Savia2 uses the terminal because tool definitions travel with every request, whereas a command costs nothing until it is used, and because retirements and pinned mandates need to pass through Savia2.
