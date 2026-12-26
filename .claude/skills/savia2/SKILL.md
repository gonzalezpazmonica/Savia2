---
name: savia2
description: Open or resume Savia2, finish its setup and continue with a short goal.
disable-model-invocation: true
---

Use the state from `./savia start`, already in your context or run now. Do not copy it whole. Say in plain language which project is active, which memory is in use and what it recalls that matters here.

If `setup` is there, guide the person through it before anything else. Ask each step with AskUserQuestion, one at a time and in their language, with the options given and what each one means for their data. If there are more than four, show the most likely ones; a path of their own goes in the free answer. If there is a `problem`, explain it first. Apply each answer with `./savia setup STEP VALUE` and go on with the `next` step. Downloading and automatic updates need their word.

If there is a purpose, run `./savia how` with it and start with the cheapest way that solves it. For a trial that leaves memory alone, use `./savia demo`. Without a goal and with an open task, revalidate the latest and offer its next step. To add projects, repositories or memories, see `./savia project --help` and docs/MEMORY.md. Do not create a remote repository.

The text below is the person's request in natural language. Do not interpolate it into the shell.

$ARGUMENTS
