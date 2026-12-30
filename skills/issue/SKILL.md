---
name: issue
description: Fix a bug by reproducing it first with a test that fails, fixing the cause, and proving the same test passes with the project's checks green. Use when the user wants a bug, failing test, error or regression fixed; not for explaining an error or exploring.
---

# Fix an issue

This skill adds method, it does not replace anything: every Claude Code ability (tools, agents, background
work, browser, containers, the user's own instructions) still applies, and the user's wishes win over any step.

`af` is the aifactory CLI given at session start.

1. **Understand**: the report, the error, the logs the user gave; the code on the path. Ask only what the code
   and the report cannot answer (expected behaviour when it is genuinely ambiguous).
2. `af task start "<issue in a few words>" --kind issue`, `af task status building`, `af checks list`.
3. `af ledger init "<the issue, stated as the correct behaviour>" "the reproduction test passes after the fix"`
   (add a clause per further symptom the report lists).
4. **Reproduce** before touching the code: a test in the project's test style that fails for the reported
   reason, run with `af run -- <test command for that test>`. It must fail *for the bug*, not for a typo.
   When a test is impossible (pure UI, environment), a recorded command or script that shows the wrong output.
   Cannot reproduce: say so to the user with what you tried; do not guess a fix.
5. **Fix the cause**, not the symptom; grep for the same pattern elsewhere and fix those instances too.
6. **Prove**: the same reproduction command again (`af run -- …`, now exit 0), then `af checks run --quiet`.
7. Claims: R1 BUILT with the passing check or command and `test:<name>`; R2 BUILT with the second, passing
   `cmd:N`. `af ledger check`. Commit (`fix: …`) on the task branch.
8. aifactory:review (one reviewer is enough for a small diff). Tell the user the cause in one or two
   sentences, the fix, and the proof.
