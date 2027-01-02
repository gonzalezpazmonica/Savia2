# Savia2 is an organic harness

A harness is what stands between you and a model: what it is shown, which tools it may use, who checks the result and what is kept afterwards. Most harnesses are fixed. They do the same on the first task and on the hundredth.

**Savia2 is organic: it adapts its own way of working to the task, and what it learned on one task changes how it does the next.** "Organic harness" is not another product. It is the name of that property of Savia2.

## The question it answers

Suppose a problem that nothing on your computer solves with the guarantees you need. You are allowed to ask a frontier model. You ask, you check the answer and you deliver.

The next day a similar case arrives, and the subscription has run out.

- What can you do now, with what you have at home, that you could not do yesterday?
- How do you know that yesterday's solution also holds for this case?
- What sign would make you discard it?

An expensive question is worth its price if it leaves behind something you can use again: a rule, a small program, a way to tell which cases need a specialist. It is worth nothing more than its answer if tomorrow you have to pay for it again.

**The measure of progress is how much useful work you can still do tomorrow if you lose access to the model that helped you today.**

## Three pieces, three questions

| Piece | The question it answers | What it keeps or changes |
|---|---|---|
| **[Cortex](https://github.com/gonzalezpazmonica/savia-cortex)** | What do we know, why do we believe it and until when does it hold? | Knowledge in its context: where it came from, where it applies, its exceptions, its evidence, and its withdrawals |
| **[Open Capability Catalog](https://github.com/gonzalezpazmonica/open-capability-catalog)** | How can it be done, and how is it checked? | Portable methods and tools, with versions, requirements and known limits |
| **Savia2** | How is it best solved here and now? | Which context, tools, executors, checks and cost to use. It remembers in Cortex which combination worked |

The same method of the catalogue can serve two people whose private rules, in their own Cortex, are different. Savia2 then composes two different ways of working. Nobody needs to see the other's data or inherit the other's authority.

Programs, local models and clients such as Claude Code, Codex or OpenCode are **executors**, and they can be replaced. Changing one must leave intact what you know, your evidence and your ability to decide.

## From one expensive question to a capability of your own

1. **Define the result before choosing a model.** The task, the errors you cannot accept, the limit of time and cost, the data allowed and who may authorise effects. Set aside examples that the author of the solution will not see.
2. **Find what is missing.** Look in your memory, your tools and the catalogue. Try the reasonable local option and keep the failure. If what is missing is a datum, a version or a permission, solve that: more inference grants no authority.
3. **Escalate only the hard part.** Send the smallest fragment you are allowed to. Ask for a solution that can be checked, its assumptions and a counterexample. Record what it cost, failed attempts included.
4. **Check the delivery and separate what was learned.** Against a valid source, a reference program or an independent review. If it is still a hypothesis, keep it as one.
5. **Write it in your memory with its scope.** What was learned, where it applies, what contradicts it and what must invalidate it.
6. **Look for the method in the catalogue before adding another.** Reuse, improve, or keep a private candidate. If a small program is enough, use it.
7. **Rehearse a cheaper way.** Remove what is not needed, change one thing and compare. Keep a way back.
8. **Start again in a clean session.** Solve unseen cases under the same criteria, without the original answer. Adopt the cheapest option among those that meet the guarantees, only for the scope that was tested.

If only a part can be transferred, keep that part. Knowing which cases need a specialist, or how to check an outside answer, also reduces dependence.

## What Savia2 may change by itself

- **During a task**, it may reorder steps, leave out context that does not help, bring a tool or change executor, within its mandate. That arrangement is discarded when the task ends. What stays on your computer about variants is which identifiers were variants and a digest of the task of each, to tell you later what became of them, and which ones failed.
- **Between tasks**, it may *propose* a lasting variant, with its scope, the evidence compared, the previous version and the condition that withdraws it. You decide, with an independent check.
- **If its code has to change**, it may prepare an isolated patch that can be undone.

What it may never do: approve itself, touch the examples set aside for evaluation, grant itself permissions, raise the budget or lower the criterion of acceptance.

These are rules for the assistant, and programs enforce only part of them: the yes where the client runs the hook, the budget of a mandate and the checks before a variant is used. The rest depends on the assistant and on the permissions of your client, as [Memory](MEMORY.md#what-is-guaranteed-and-what-is-not) explains.

Permission to ask a provider, to keep the result, to derive a method from it, to reuse it for someone else and to publish it are five different permissions. Where evidence for one is missing, that use waits.

## Variants: a lasting change you approve

A variant is a note that says: for this task and this scope, use this kept tool at this digest, with these settings, on this evidence, and this would make it wrong. Nothing uses it until you approve that exact text. A review proposes its outcome as a lesson that names the variant used, the exact tool and its evidence, but writing the lesson does not write the variant: somebody has to propose it, and you decide. The program asks for no independent check before that.

```bash
./savia variant propose sort-parts --tool compare-refs --scope origin=north --scope format=v1 \
  --set case=ignore --set "ignore=- " --set zeros=count \
  --evidence ev:12 --invalid-if "North changes its references" --source "review of 2026-12"
./savia how "sort parts" --scope origin=north --scope format=v1     # the way, and why, in one line
./savia variant run sort-parts --scope origin=north --scope format=v1 -- ab-001 AB001
```

`--from ID` names the note it rests on: withdraw that note and the variant goes with it. If that note is a variant, the note it rests on counts too, and so on. The tool receives `--settings=JSON` first and then the arguments after `--`. It exits 0 with its answer and 3 when it cannot decide that input. An exit of 126 or 127, or a signal, means that it could not run: nothing is held against the variant. Anything else means that the combination does not work.

During a task Savia2 takes, on its own, the newest approved variant in force for the exact scope. One that fails is set aside for the one before it that still holds, and why is written down without the data of the task, so that the same words and tool are not tried again.

Before every use the note is read by its identifier: still in force, same scope key by key, tool at the digest it names. A search only finds it. A scope with no variant goes to review, however similar another one is, and so does a task when the memory cannot say whether a variant is still in force. A note withdrawn on this computer, or approved to be withdrawn or replaced, no longer counts even if the memory still shows it: that goes for the variant, its source and the note of its tool.

A mandate takes a variant with `task create --variant ID --scope KEY=VALUE`, one `--scope` per key: the same check, and its package carries the settings. The mandate keeps only identifiers and digests of the variant; the rest is read from its note when it is needed. A lesson names the evidence: once its variant no longer counts, a lesson that waits for you loses those words, and one already saved is not quoted, by `memory read` either. The note itself is not erased: copies and exports still hold it.

What it does not do:

- It does not check that a note was approved through Savia2. A note in that form that another program writes into the same memory counts the same, but it can only choose among tools that you already keep.
- A rejection stays on this computer. To try again, propose the variant anew with something changed, such as its evidence. The same words from another source are still rejected.
- It does not decide what a task is, or its scope. Whoever calls declares them.

## What is there today, and what is not

Savia2 does not claim more than it has been seen to do. See [Verification](VERIFICATION.md).

| Part | Today |
|---|---|
| Tools before tokens: a script kept once is free the next time | Done. [Tools](TOOLS.md) |
| Each review proposes its outcome, and you approve what is saved | Done. [Delegation](DELEGATION.md), [Memory](MEMORY.md) |
| A withdrawn note stops the tool or the conclusion that rested on it | Done |
| Components improve in their own repositories and are rehearsed before being adopted | Done. [Evolution](EVOLUTION.md) |
| Comparing the same executor with and without a method, on the same cases | `tools/compare.py`. [Economy](ECONOMY.md) |
| An approved variant changes the next choice of way for its scope, and says in one line why | Done. [Variants](#variants-a-lasting-change-you-approve) |
| A variant checked by its identifier, scope, state and tool digest before it is used | Done. [Variants](#variants-a-lasting-change-you-approve) |
| Unseen cases written by someone other than the author of the solution | In progress, first with synthetic data |
| Results with real models and real recurring work | Not yet |

## What can be claimed from a result

Three different questions need three different comparisons.

| Question | Test | What you may conclude |
|---|---|---|
| Does the method give the local executor a capability? | The same executor with and without the method, in separate sessions, same unseen cases and limits. The level required is fixed beforehand | Evidence of acquisition in that scope, if before it fell short and now it reaches the level without critical failures |
| Does the system depend less on the provider? | Disconnect the service, restart and count what is solved locally with the agreed guarantees | A deterministic program can give autonomy to the whole. It proves nothing about the weights of any model |
| Was it worth the cost? | The whole cost of the same volume of work before and after, with equal quality and coverage | Keep apart the saving observed, the saving forecast and the continuity gained |

A second task that goes well is a first sign, not a proof. Count human minutes and fixed fees apart, and leave unknown costs without an estimate.

## Who it is for

Access to computing and to frontier models will not be evenly spread. A person with a home computer can still compete on concrete problems if they know their ground, reuse what they learned and share with others the cost of developing methods. That depends on who can consult, take away, maintain and reuse what was learned. Savia2 is built so that the answer is: you.
