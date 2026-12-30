---
name: ledger
description: The requirements ledger — every clause of a request with its state and a proof that actually ran (checks, recorded commands, tests, changed files), checked by the af CLI instead of trusted. Use whenever you build something against acceptance criteria and before saying anything is done, tested or verified.
---

# Requirements with proof

Adapted from the TASKS.md build-ledger format (github.com/taskade/tasks.md, Apache-2.0). `af` is the aifactory
CLI given at session start (`python3 …/scripts/af.py`, also `$AF`).

## Clauses

`af ledger init "clause" "clause" …` (or `--file criteria.md`, one per line; `--append` to add). One clause per
acceptance criterion: observable, in the user's words. Each starts **OPEN** and is referred to as `R<n>`.

## Evidence

Record proof as you work; only results on the **current** code count (a result recorded before the code last
changed is stale):

- `check:<name>` — a project check that passed: `af checks run` (lint, typecheck, test, build from the CI,
  the manifests or `.claude/aifactory.json`).
- `cmd:<n>` — a command that exited 0: `af run -- <command>` prints `[cmd N]`. Use it for reproduction tests,
  a curl against the running app, a Playwright script, a migration.
- `test:<name>` — a test name that appears in the output of a passing, current check or command.
- `file:<path>` — a file changed by the task: proves that something **exists**, never that it works.

## Claims

`af ledger claim R<n> <STATE> [--kind behaves|exists] [-e <ref>]… [--note "…"]`

- **BUILT**: done, with evidence. `behaves` (something happens; the default) needs a check, command or test;
  `exists` (a file, a page, a doc is there) may rest on `file:`. Reading code is never proof that it runs.
- **DEFAULTED**: met with a default the user can easily change; `--note` says which default.
- **DECLARED**: only the user can supply what is missing (an outside account, an irreversible decision, data that
  does not exist yet); `--note` says what. A detail you could have defaulted is not DECLARED.
- **OPEN**: not done or not proved.

`af ledger check` verifies every claim against what ran: a reference that never ran, failed, is stale or names
an unchanged file sends the clause back to OPEN; `behaves` proved only by files becomes **WRITTEN** (written,
not observed). Exit code 0 only when every clause is BUILT or DEFAULTED. It writes LEDGER.md in `af where`.

## Rules

- Never call anything verified, tested, working or complete without an observed, current result.
- Report to the user from `af ledger check`, not from memory: proved, defaulted (which default), open, what
  they must supply.
