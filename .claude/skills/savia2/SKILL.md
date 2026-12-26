---
name: savia2
description: Open or resume Savia2, check Cortex and the catalogue, and continue with a short goal.
disable-model-invocation: true
---

Run `./savia start` at the root and read its JSON. Do not copy the whole report. Say in plain language which Cortex is selected, whether you can write to it, and whether the open catalogue is connected. If the space is new, explain that it is independent. Do not assume it holds earlier memory.

If the catalogue is not connected and a clone exists, `./savia catalog connect` finds it and runs its client from then on: ask first. Downloading it with `--clone` also needs the person's word.

If there is a purpose, start with the smallest useful operation. To connect an existing Cortex, read only the connection section of docs/CORTEX.md. For a trial that leaves memory alone, use `./savia demo`. Without a goal and with an open task, revalidate the latest and offer its next step. On a first start without a goal, offer to connect the usual Cortex or begin locally. Do not create a remote repository.

The text below is the person's request in natural language. Do not interpolate it into the shell.

$ARGUMENTS
