# What Savia2 may change by itself

Savia2 adapts how it works to the task. A lesson that you approved can change which way it takes later, and it can say why. This page draws the line between what it does on its own, what it can only propose and what it never does.

## During a task, on its own

- Pick, among the variants that you approved, the newest one that is in force for the exact scope of the task.
- Set aside a variant that fails, take the one before it that still holds, and write down why, without the data of the task, so that the same words and tool are not tried again.
- Send the task to review when no variant holds, or when the memory cannot say whether one is still in force.
- Note which identifiers were variants, to tell you later what became of them. That note can never enable one.

None of this changes what is in your memory or what a tool does.

## Between tasks, only as a proposal

- The outcome of a review, as a lesson that names the variant used, the exact tool and its evidence.
- A variant: for this task and this scope, this tool at this digest, with these settings, on this evidence, and what would make it wrong.
- A correction or a withdrawal of any of them.

Nothing is used until you approve that exact text. Writing the lesson does not write the variant: somebody has to propose it, and you decide.

## Never

- Approve its own proposal.
- Touch tests or cases that are reserved to judge it.
- Give itself permissions.
- Raise a budget.
- Lower the criterion by which its work is judged.

These are rules for the assistant, and programs enforce only part of them: the yes where the client runs the hook, the budget of a mandate and the checks before a variant is used. The rest depends on the assistant and on the permissions of your client, as [Memory](MEMORY.md#what-is-guaranteed-and-what-is-not) explains.

## A variant, step by step

```bash
./savia variant propose sort-parts --tool compare-refs --scope origin=north --scope format=v1 \
  --set case=ignore --set "ignore=- " --set zeros=count \
  --evidence ev:12 --invalid-if "North changes its references" --source "review of 2026-12"
./savia how "sort parts" --scope origin=north --scope format=v1     # the way, and why, in one line
./savia variant run sort-parts --scope origin=north --scope format=v1 -- ab-001 AB001
```

`--from ID` names the note it rests on: withdraw that note and the variant goes with it. The tool receives `--settings=JSON` first and then the arguments after `--`. It exits 0 with its answer and 3 when it cannot decide that input. An exit of 126 or 127, or a signal, means that it could not run: nothing is held against the variant. Anything else means that the combination does not work.

Before every use the note is read by its identifier: still in force, same scope key by key, tool at the digest it names. A search only finds it. A scope with no variant goes to review, however similar another one is. A note withdrawn on this computer, or approved to be withdrawn or replaced, no longer counts even if the memory still shows it: that goes for the variant, its source and the note of its tool.

A mandate takes a variant with `task create --variant ID --scope KEY=VALUE`, one `--scope` per key: the same check, and its package carries the settings.

## What it does not do

- It does not check that a note was approved through Savia2. A note in that form that another program writes into the same memory counts the same, but it can only choose among tools that you already keep.
- A rejection stays on this computer. To try again, propose the variant anew with something changed, such as its evidence. The same words from another source are still rejected.
- It does not decide what a task is, or its scope. Whoever calls declares them.
