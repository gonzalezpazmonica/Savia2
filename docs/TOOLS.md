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

It answers without a model: in about 0.6 s with the catalogue in use, and in 1.8 s if nothing fits and it has to search by meaning. With tools of your own, it also reads your memory to leave out the withdrawn ones. The project is read as data: nothing runs until your client allows the command. It compares words, so name the task briefly. English works everywhere; tools of the catalogue are also found in Spanish.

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

## See what a goal could use

When a goal takes several steps, the assistant splits it into one to four jobs and the catalogue in use looks for a method for each:

```bash
./savia cap plan "Open a small bakery" --job "finance: forecast the cash flow of the first year" --job "law: list the licences a food shop needs" --done-when "A plan with costs and dates"
```

It gives the candidates of each job, where each one comes from, with its marks (`unconfirmed source` stays visible), and which jobs nobody serves. Savia2 neither invents the jobs nor shares them out.

It only looks: nothing is activated or chosen, and the state of the catalogue stays as it was. Savia2 keeps the plan it showed and gives it a number, such as `g-1a2b3c4d`. A candidate is not advice: [whether they help has not been measured](VERIFICATION.md#the-plan-of-the-catalogue).

## Choose, check and note how it went

```bash
./savia cap choose g-1a2b3c4d 1 savia-skill-finance-cash-flow-analyst   # or: none
./savia cap show savia-skill-finance-cash-flow-analyst --plan g-1a2b3c4d
./savia cap check g-1a2b3c4d
./savia cap outcome g-1a2b3c4d worked                                   # failed, blocked, unused, partly
./savia cap outcome g-1a2b3c4d ID=worked OTHER-ID=failed                # with several methods
```

`choose` takes one candidate for one job of that plan, by its number, or `none` to do that job without a method. The first time it changes nothing: it gives the exact text of the choice, with the marks of the candidate (`unconfirmed source` included). The assistant asks you with that text under three options, ✓, ✎ and ✗, the same question and the same check as for [a proposal of memory](MEMORY.md). Only after your ✓ does the same command make the choice.

- **One yes, one choice.** It does not serve for another candidate, job or plan, nor twice. If what you were shown changes, it asks again. A job is decided once in each plan; to decide again, ask for a new plan.
- **Only Claude Code, for now.** Where no program records your answer, nothing is chosen or noted. Unlike memory, a yes declared by the assistant is not enough here. The yes stops mistakes, not [someone who can already write in your profile](../SECURITY.md#what-it-does-not-stop).
- **`none`** is noted by Savia2. The catalogue is not called and counts nothing.
- **`show --plan`** tells the catalogue that the method was read. It only counts a result for methods that were read.
- **`check`** shows your finish line and what the catalogue asks to see. It decides nothing: you say whether it worked.
- **`outcome`** needs your ✓ too. The screen says, method by method, what the catalogue will count and what it will not. [How a result is counted](#how-a-result-is-counted).

### How a result is counted

| You say | The catalogue |
|---|---|
| `worked`, `failed` | Counts it for that method, as seen by a person, if it was read |
| `blocked` | Is told, and counts nothing: something around the method did not let it run. It can be noted later |
| `unused`, `partly` | Is not called. Savia2 notes it |

With one method, `cap outcome PLAN RESULT` is enough. With several, `worked` and `failed` send nothing and ask whose result it is: name each one as `ID=RESULT`. A method you do not name is not counted, and can be said later. Only the identifier of the method, the result and who saw it are sent; the catalogue knows which edition was read.

If the catalogue gets one result and refuses another, the answer says `partial`, and only what says `counted` is there. Run the same command again: it asks for your ✓ again and sends what is missing, never twice what was confirmed. A catalogue from before it took a result for one method gets no such result: Savia2 notes it and says so. With a single method it still counts `worked` and `failed`.

`check` also shows the trail: what was chosen, when, the text you said yes to, and which methods the catalogue was told were read (`unconfirmed` if that was cut, or if the catalogue does not show it as read, for instance because the method did not fit in its budget). If an earlier choice was cut, the text of the next one names the method that the catalogue may still follow. Each command asks the catalogue for one fixed action, and `./savia call catalog evolve` is refused, so Savia2 cannot undo or forget anything there. You can, by hand, with the catalogue's own client, where the project is the folder `evolve/PLAN` of your Savia2 profile (`./savia doctor` shows it):

```bash
GIT_CEILING_DIRECTORIES="PROFILE/evolve" python3 "CATALOGUE/tools/capabilities.py" evolve --undo --project="PROFILE/evolve/g-1a2b3c4d"
python3 "CATALOGUE/tools/capabilities.py" evolve --forget experience    # every result noted, of every project
```

Undoing there does not erase the trail of Savia2. If a choice is cut halfway, the trail says `unconfirmed`: the catalogue may or may not have moved, and `check` shows what it has.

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

### Withdraw it

Withdraw the note of a tool and the tool stops. `tool use` does not run it and says why, `how` and the start of a session no longer offer it, `tool list` shows it apart, and it cannot check a delivery. It stays off even if the memory stops answering later.

Nothing is deleted or written back on its own. The script stays in your private profile, and the message says where. To remove it, `./savia tool drop NAME --reason "…"`. To keep it again, save the script that `./savia tool show NAME` prints to a file and run `tool keep` as the message writes it, with its sample: you approve it as the first time. Cortex does not take back a withdrawn text, so the new note says when it was kept again. So does the note that a tool kept while the memory does not answer has to send, because it could not refuse it until later. A Savia2 from before this change cannot recover a note that says so.

`tool drop` also sets aside a note of the tool that still waits, so it does not reach the memory afterwards. Nothing deletes that file: it holds the whole script, in the `outbox` folder of your private profile, with a name ending in `.dropped`. `tool drop` gives its path in `set_aside`, with the `rm` command that deletes it.

When `tool keep` or `tool recover` gets its note confirmed, any other note of that tool and script still waiting for the same memory is removed from the outbox, so it cannot arrive as a twin or come back after a withdrawal. If the memory does not confirm, a waiting note of that same script stays.

The last keep is the one that counts. A note of another card of the tool (another script, or other words for it) that still waits for the same memory is set aside in the `outbox` folder, with a name ending in `.replaced`, and `tool keep` gives its path in `set_aside` with the `rm` command that deletes it.

The profile remembers the last note the memory confirmed, also after you keep other editions. If you keep that card again, unchanged, while the memory does not answer, nothing new is queued and `tool keep` says `saved before, not checked now`. That does not apply once a later edition has reached the memory: then the note is sent again. Should that note have been withdrawn from another computer, the tool turns off when the memory answers, and you can keep it again then. A change of `--does` or of the sample made while the memory does not answer does queue its note, and once delivered it stays beside the earlier one. So does going back to an edition after a later one reached the memory.

Withdrawing a note, or correcting it by hand, also stops what still waits to say it again. A waiting note of the same tool and script, for the same memory, is set aside in the `outbox` folder with a name ending in `.withdrawn`, the tool turns off, and the answer gives its path in `set_aside` with the `rm` command that deletes it. If your correction still holds the same script, the tool goes on with that note. Cut halfway, it is finished the next time that what you approved is delivered. This covers withdrawals made with Savia2 on this computer. One made from another computer or another client does not reach this outbox, so the waiting note is still delivered. Neither does it stop a note that another session is delivering at that moment.

Only a withdrawal turns it off. In these cases it runs and `tool use` says so in `memory`:

| What happens | Why it still runs |
|---|---|
| The memory does not answer | The note could not be checked |
| The note is still waiting to reach the memory | It was not delivered yet |
| The note is not in the memory in use, for instance its file was deleted by hand from a folder of notes | That is not a withdrawal |
| The tool was kept before notes were linked, and no note has its exact text | Its note is not known. Keep it again to link it |
| The memory has a newer edition than this profile | `tool recover` brings it |

Only a note later than the withdrawn one counts. An older one left alive, of the same script or of another, as when a note reached the memory late and did not replace it, does not keep the tool on, and `tool list` does not offer to recover it.

The profile where you keep a newer edition is already up to date, so replacing the old note does not stop anything there. Tools of the catalogue have no note: they follow [the catalogue](#bring-one-from-the-catalogue).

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
