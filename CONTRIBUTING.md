# Contributing to Savia2

Open an [issue](https://github.com/gonzalezpazmonica/Savia2/issues) before a large change, to agree on it. Vulnerabilities go through the [private channel](SECURITY.md#report-a-vulnerability).

## Where it belongs

Savia2 is small on purpose. It keeps judgement, assignments and the thread between sessions. The rest has its own home:

| Improvement | Repository |
|---|---|
| A method, a better search, a domain | [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog) |
| How notes are stored, searched or withdrawn | [Savia Cortex](https://github.com/gonzalezpazmonica/savia-cortex) |
| Domes and hybrid search | [Savia Vaults](https://github.com/gonzalezpazmonica/savia/tree/main/projects/savia-vaults) |

If it can live there, Savia2 gains it [without a change here](docs/EVOLUTION.md).

## A useful report

Give the version (`./savia --version`), the output of `./savia doctor`, what you ran and what you expected. `doctor` prints local paths: review it first. Reproduce it with made-up data, never with real notes.

## A change

1. Start with a test that fails without it. Tests use synthetic data and no network.
2. Use only the Python standard library. Support Python 3.10.
3. Write in English. Say what was checked and what was not.
4. Do not edit `vendor/`, and do not depend on anything of the catalogue or Cortex outside [`s2/contracts.py`](s2/contracts.py).
5. Run the checks and open a pull request:

```bash
python3 -B -m unittest discover -s tests
ruff check . && ruff format --check .
```

By contributing, you agree to license your work under the [MIT licence](LICENSE) of the project.
