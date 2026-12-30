---
name: spec-kit
description: Write project constitutions, feature specs, plans and task lists in the GitHub Spec Kit format, so any agent (or a human with Spec Kit installed) can continue the work. Use when writing or updating constitution.md, spec.md, plan.md or tasks.md.
---

# Spec Kit format

Spec-driven development after [GitHub Spec Kit](https://github.com/github/spec-kit) (MIT). The files
live in the project's repository, so they outlive any tool: a person can continue with `/speckit.*`
commands in their editor, and specs written by hand are read the same way.

## Layout (repository root)

- `.specify/memory/constitution.md`: the project's non-negotiable principles. One per project.
- `specs/<NNN>-<slug>/`: one directory per feature. `NNN` is the next free three-digit number in
  `specs/` (001, 002…); `slug` is 2–4 lowercase words joined by `-`.
  - `spec.md`: **what** and **why**. No technology, no file names.
  - `plan.md`: **how**: technical context, constitution check, structure, decisions.
  - `tasks.md`: ordered, dependency-aware checklist.
  - optional: `research.md`, `data-model.md`, `contracts/`, `quickstart.md`, `checklists/`.

## spec.md

```
# Feature Specification: <name>
**Feature Branch**: `<NNN-slug>` | **Created**: <YYYY-MM-DD> | **Status**: Draft | **Input**: User description: "<request>"
## User Scenarios & Testing *(mandatory)*
### User Story 1 - <title> (Priority: P1)
<journey in plain language> · **Why this priority** · **Independent Test**
**Acceptance Scenarios**: 1. **Given** … **When** … **Then** …
### Edge Cases
## Requirements *(mandatory)*
### Functional Requirements   - **FR-001**: System MUST …
### Key Entities              (only if data is involved)
## Success Criteria *(mandatory)*
### Measurable Outcomes       - **SC-001**: … (measurable, technology-agnostic)
## Clarifications
### Session <YYYY-MM-DD>       - Q: … → A: …
## Assumptions
```

- Stories are prioritised (P1 = MVP) and each is independently testable and demonstrable.
- Anything still unknown is marked inline: `[NEEDS CLARIFICATION: <what is missing>]`. Never guess a
  decision that changes what gets built; record reasonable defaults under Assumptions instead.
- Answers from an interview go under `## Clarifications` exactly as `- Q: <question> → A: <answer>`
  and are also applied to the sections they affect.

## plan.md

`# Implementation Plan: <name>` with `**Branch** | **Date** | **Spec**: [spec.md](./spec.md)`, then
`## Summary`, `## Technical Context` (Language/Version, Primary Dependencies, Storage, Testing, Target
Platform, Project Type, Performance Goals, Constraints, Scale/Scope; unknown → `NEEDS CLARIFICATION`),
`## Constitution Check` (each principle: pass, or the justified exception), `## Project Structure`
(documentation tree + real source tree, **Structure Decision**), `## Complexity Tracking` (only for
violations that must be justified).

## tasks.md

`# Tasks: <name>`. Lines are `- [ ] T001 [P] [US1] Description with exact file path`:
`[P]` = can run in parallel (different files, no dependency); `[USn]` = the user story it serves
(absent for Setup, Foundational and Polish). Phases in order: `## Phase 1: Setup`, `## Phase 2:
Foundational` (blocks every story), `## Phase 3: User Story 1 - <title> (Priority: P1) 🎯 MVP`, one
phase per further story, `## Phase N: Polish & Cross-Cutting Concerns`, then `## Dependencies &
Execution Order`. Each story phase ends with a **Checkpoint** saying how to verify it alone. Done tasks
are ticked `- [x]`. Every FR-/SC- item maps to at least one task, every task to a story or requirement.

## constitution.md

`# <Project> Constitution`, `## Core Principles` (`### I. <Name>` + concrete, testable rules; mark
`(NON-NEGOTIABLE)` where it applies), optional sections (constraints, workflow, quality gates),
`## Governance`, and `**Version**: x.y.z | **Ratified**: <date> | **Last Amended**: <date>`. Principles
come from evidence (the project's CI, lint config, docs, decisions the human made), never invented.
