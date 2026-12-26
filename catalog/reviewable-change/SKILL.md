---
name: reviewable-change
description: Prepares a minimal, reproducible code change, test or patch, with limits and a review tied to the version.
license: MIT
metadata:
  version: "0.2.0"
---

# Bounded change proposal, regression tests and risks

Start from the requested behaviour and a case that fails before the change. Delimit the files allowed, the data that belong to others and the mandatory tests. State the smallest cause that fits the facts. If the base fails too, separate the shared problem.

Draft a patch proposal from the material allowed. Applying changes needs an executor with specific permission over a working copy. This profile only proposes. Keep existing tests and controls. Separate installation failures from product failures.

Deliver a reproducible diff or plan, the adverse case that puts it to the test, the results observed and what could not be run. Only evidence from the current revision counts. If the revision changes, drop the earlier verdict. A failure without new evidence stops the retry.

## Minimal control case

An empty-list case, a non-empty control and a diff are proposed. Without an observed run, the tests are reported as pending.
