---
name: spec-writing
description: Write plans and implementation specs that cheaper builder models can execute exactly. Use when planning a feature or designing its file-level implementation.
---

# Spec writing for builder models

A cheap builder follows text literally and fills gaps with guesses. A good spec removes the guesses.

## Plan level
- Tasks sized for one builder session (roughly ≤ 5 files, ≤ 300 changed lines).
- Dependency order; no task needs a later one.
- Each task names files and its tests.
- Acceptance criteria are observable: a test name, a command output, an HTTP response.
- Write assumptions explicitly instead of leaving questions open.

## Spec level (per task)
1. **Files**: exact paths; create or modify; for modifications, the function or block.
2. **Interfaces**: full signatures with types; request/response shapes with field names and types; error types and when each is raised.
3. **Behaviour**: numbered steps; every branch; validation rules with limits; what is logged.
4. **Tests first**: test file, test names, inputs, expected outputs, fixtures to reuse.
5. **Done when**: commands that must pass.
6. **Do not**: files and behaviour that must not change.

## Anti-patterns
- "Handle errors appropriately" → say which errors and what happens.
- "Add tests" → name them.
- "Refactor as needed" → forbid unrelated refactors.
- Pseudocode that contradicts the project's real APIs: check names in the code first.
