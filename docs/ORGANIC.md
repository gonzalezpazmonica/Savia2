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

- **During a task**, it may reorder steps, leave out context that does not help, bring a tool or change executor, within its mandate. That arrangement is discarded when the task ends.
- **Between tasks**, it may *propose* a lasting variant, with its scope, the evidence compared, the previous version and the condition that withdraws it. You decide, with an independent check.
- **If its code has to change**, it may prepare an isolated patch that can be undone.

What it may never do: approve itself, touch the examples set aside for evaluation, grant itself permissions, raise the budget or lower the criterion of acceptance.

Permission to ask a provider, to keep the result, to derive a method from it, to reuse it for someone else and to publish it are five different permissions. Where evidence for one is missing, that use waits.

## What is there today, and what is not

Savia2 does not claim more than it has been seen to do. See [Verification](VERIFICATION.md).

| Part | Today |
|---|---|
| Tools before tokens: a script kept once is free the next time | Done. [Tools](TOOLS.md) |
| Each review proposes its outcome, and you approve what is saved | Done. [Delegation](DELEGATION.md), [Memory](MEMORY.md) |
| A withdrawn note stops the tool or the conclusion that rested on it | Done |
| Components improve in their own repositories and are rehearsed before being adopted | Done. [Evolution](EVOLUTION.md) |
| Comparing the same executor with and without a method, on the same cases | `tools/compare.py`. [Economy](ECONOMY.md) |
| A lesson that changes the next choice of way, and says in one line why | In progress |
| A rule checked by its identity, scope, state and version before it is used | In progress, with Cortex |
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
