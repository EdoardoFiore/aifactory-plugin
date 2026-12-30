---
name: quick
description: A small, well-defined change (a copy fix, a config value, a one-file bug fix) done directly with the project's checks and one proved requirement, without planning ceremony. Use when the user wants a small change made with proof; for an ordinary small edit, just make it.
---

# Quick change

This skill adds method, it does not replace anything: every Claude Code ability (tools, agents, background
work, browser, containers, the user's own instructions) still applies, and the user's wishes win over any step.

`af` is the aifactory CLI given at session start.

1. If the request needs a decision the user has not taken, or touches more than a few files, switch to
   aifactory:feature (or aifactory:issue for a bug).
2. `af task start "<request in a few words>" --kind quick` (a branch `af/<slug>`), then `af task status building`.
3. `af ledger init "<the request, as an observable result>"`.
4. Make the change the way the project's code already does it. Grep for every other place that states the same
   fact and change those too.
5. `af checks run --quiet`; for a behaviour, a recorded command that shows it (`af run -- …`).
6. `af ledger claim R1 BUILT -e check:test -e cmd:N` (or `--kind exists -e file:<path>` for pure content), then
   `af ledger check`. Commit on the task branch.
7. Tell the user what changed and the ledger line.
