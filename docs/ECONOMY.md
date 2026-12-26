# The cost of an answer that stays valid

The unit of comparison is **one checked, useful result**. A short turn that forces the work to be redone can cost more than a well-bounded investigation. An unknown cost stays unknown.

The first saving is not to ask a model what a program can answer. [Tools first](TOOLS.md) explains how Savia2 looks for it, and `./savia economy` counts how often it happens.

## Design choices and how to test them

[Freehand](https://github.com/microsoft/FreeHand) explores the model's autonomy with a short description, one general tool and control of the context. Its [reference prompt](https://github.com/microsoft/FreeHand/blob/141b2a78c5ffd999bca51bbfd2f67be78e660856/src/freehand/prompt.md) suggests a useful experiment: before prescribing a procedure, measure what it adds for the receiver in front of you.

| Choice in Savia2 | How to check it |
|---|---|
| Tools before methods, and methods before models | `./savia economy`: uses of your tools against assignments |
| Short outputs | `COMMAND 2>&1 \| ./savia brief` shows 1,600 characters and keeps the rest at hand |
| Short project instructions | `wc -wc CLAUDE.md`, only part of what Claude receives |
| Discovery on demand | More than 4,000 methods, none registered in the client. `cap search` returns five short lines |
| Freedom of method | Compare `task delegate ID --free` with the same assignment including the guide |
| Recoverable context | `task package ID` recovers the assignment without copying a conversation |
| One budget | One assignment by default, two at most with a grounded correction |
| Recall with a budget | At most about 1,600 characters of memory at each start |
| No waiting loops | No daemon or nested sessions. One short process a day looks for new editions, only with `follow` |

## See consumption

For an interactive session with a counter, leave Claude and run `./tools/with-pulse` in the project terminal. It passes the setting to that session only.

The [Claude Code status line](https://code.claude.com/docs/en/statusline) gives the percentage of context, the input and output of the window, and an estimate in USD if the client exposes it. The estimate is not the charge of your plan, and says nothing about the remaining quota. The counter is for the person and is not injected into messages. The script keeps no log.

If the environment has `ANTHROPIC_API_KEY`, `./savia start` reports that it is there without printing it. Check which account is active in your client.

## Recommended experiment

**Question.** Is it worth coordinating a review of premises through Savia2 when a source changes? A is the clean client with the same materials and means of verification. B adds the candidate method. To study the cost of the guide alone, keep the coordinator fixed and change only the guide.

1. Hold back cases with an instruction embedded in a source, a withdrawn decision and another valid for independent reasons. Set the marking criterion and the failure that suspends the trial.
2. Match model, effort, date, tools, permissions, materials, deadline, initial cache and review environment. Alternate the order. Run in separate spaces with synthetic data.
3. In each observation, add up every attempt, check and recovery. Separate model turns, actions, human time, observed consumption and cost. Use a different case identifier for each repetition.
4. If the cheapest method accepts withdrawn data or gives authority to a source, discard it for that use. If quality holds, compare human minutes and resources per valid result.

```bash
python3 -B tools/compare.py < examples/pairs.json
```

The data are invented to test the comparison. A spends 1,300 input tokens on two valid results. B spends 910 on one valid result and one failure. B looks cheaper by volume and costs 260 tokens more per success. The missing monetary value stays `null`. No saving has been measured for your plan.
