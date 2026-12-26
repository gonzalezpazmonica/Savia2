# Tools first

**Burning tokens is the last resort.** A model is good at understanding what you want and at choosing the way. Counting, searching, comparing, converting and checking are done better by a program: it costs nothing to repeat, gives the same answer every time and can be tested.

So in Savia2 the model orchestrates and tools solve. If one command it knows is enough, it runs it. If not, it goes down this ladder, and only when a step is not enough:

| Step | Where it comes from | Cost of repeating it |
|---|---|---|
| 1. What is known | Your memory | A short reading |
| 2. A tool of yours | Kept by Savia2 | None beyond the call |
| 3. A task of the project | `package.json`, Makefile, justfile, `scripts/`, .NET, Rust, Go, Java | None beyond the call |
| 4. A tool of the catalogue | [Ready to bring](#bring-one-from-the-catalogue), and then it is step 2 | One approval |
| 5. A program | What is installed: `rg`, `jq`, `git`… | None beyond the call |
| 6. A new tool | The model writes a small script, once | It becomes step 2 |
| 7. A method | [The catalogue](CATALOG.md), for what needs judgement | The model thinks |
| 8. Another model | [A mandate](DELEGATION.md) with a budget | A whole assignment |

## Find the way

```bash
./savia how "count open orders"
```

It answers without a model: in about 0.6 s with the catalogue in use, and in 1.8 s if nothing fits and it has to search by meaning. The project is read as data: nothing runs until your client allows the command. It compares words, so name the task briefly. English works everywhere; tools of the catalogue are also found in Spanish.

## Bring one from the catalogue

The [Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog#tools-answers-without-a-model) also carries tools: SQL over CSV and JSON files, the outline of a source file, the patterns of a log, the failures of a test run, broken links, secrets and more. `how` offers the one that fits:

```bash
./savia how "total by month from a csv"
./savia tool bring query-table                  # what it does, its usage and where its code is
./savia tool bring query-table --digest HASH    # rehearse it and keep it, as `how` prints it
./savia tool use query-table -- "SELECT shop, sum(units) FROM sales GROUP BY 1" sales.csv
```

It is kept only if it gives on your computer, twice, the exact output its author published. Claude Code asks you, once, and it then serves every project. It is not copied to your memory, because the catalogue already keeps it.

New tools reach Savia2 with each edition of the catalogue, without changing Savia2. If one you use has a newer edition, `how` and `tool list` say so and you decide. If the catalogue withdraws it, it stops running here.

## Keep what worked

The first time, a problem may need a model that writes a script. The second time it should not.

```bash
./savia tool keep csv-rows rows.py --does "Count data rows in a CSV file" --sample=data.csv
./savia tool use csv-rows -- data.csv
```

- **It is rehearsed.** It runs twice with the sample. If it fails, gives two different answers or changes the repository, it is not kept.
- **You approve it once.** Claude Code asks you before `tool keep` and `tool bring`, whatever else you have allowed. From then on, what runs is that exact text.
- **It works anywhere.** The script is saved in the memory of its project. On another computer, `how` finds it and `tool recover` shows it before keeping it.
- **It stays in its project.** Use `--shared` for all of them.
- **If it changes something**, keep it with `--changes`. It is not rehearsed, and every use needs `--write` and your permission.

Tools receive a short list of environment variables, so your tokens and keys stay out. Do not write secrets in a script: your memory would hold them. `tool list`, `tool show` and `tool drop` manage them.

## Read less

In Claude Code this happens by itself, before the model reads anything and without spending a token:

- **A long output arrives reduced.** From 6,000 characters, a command leaves in the conversation its errors, its end and its start, up to 3,000 characters, with line numbers and what is missing. A command whose purpose is to read a text, such as `cat` or `git diff`, is not reduced.
- **The same output is not read twice.** If a command prints exactly what it printed before in the conversation, one line says so.
- **Nothing is lost.** The whole output waits in your private profile, and the notice says how to read it: `./savia brief o-1a2b3c4d --find checkout`. The last forty are kept, for up to a day.

Claude Code does not let anyone change the output of a command that **fails**. If it may fail with a long one, and in other clients, use a pipe:

```bash
npm test 2>&1 | ./savia brief
```

A pipe loses the exit code. If it matters, keep the command as a tool, which reports `passed`. To turn off the automatic part, set `SAVIA2_BRIEF=off` before opening the client.

## Check without a reviewer

A criterion that a program can decide does not need a model:

```bash
./savia task create write-tests "Tests for the price rules" --criterion "They pass" --criterion "They cover the edge cases" --check c1=run-price-tests
```

When the file is delivered, the tool receives its path. Exit code 0 passes the criterion and any other refutes the delivery. If the tools decide everything, the task ends there; if not, the reviewer only looks at the rest. Nobody else can sign what a tool decides.

Before paying a model, `task create` looks for a tool of yours, or a task of the project, that may already do the same. If it finds one it stops, and going on needs a reason: `--because "…"`.

## See if it works

`./savia economy` counts uses of your tools, assignments to a model, deliveries checked by tools and the size of outputs before and after. They are counts, with no text of your work. They are bytes and not tokens, and they do not prove a saving: the model could have solved it with less. To know it, [measure it with your client](ECONOMY.md#measure-it-with-your-client).

## Limits

- The model may ignore the first steps of the ladder. The last one is enforced: `task create` stops if a tool may do the job, and Claude Code cannot start the agents of Savia2 without that task. Your own agents are not affected.
- Two equal runs with one sample do not prove that a script is right, only that it is stable there. Read it before you approve it.
- A read-only tool is declared, not confined. The check looks at the Git state of one repository; a script can still write elsewhere or use the network.
- Judgement is not a calculation. A tool can say that a text has a date, not that the decision is fair.
