---
name: new-product
description: "Turn an idea into a working product the user can try: domain research by researcher agents, an interview in rounds, spec and glossary, a plan, slices built by builder agents, checks, requirements with proof, review and a running demo. Use when the user wants something that does not exist yet built as a product (\"vorrei un gestionale per…\", \"fammi un'app che…\")."
---

# New product from an idea

This skill adds method, it does not replace anything: every Claude Code ability (tools, agents, background
work, browser, containers, the user's own instructions) still applies, and the user's wishes win over any step.

The result is a product a non-technical user can open and use: real pages, real data flows, realistic demo
data, no placeholders. You orchestrate and decide with the user; agents study, build and judge. `af` is the
aifactory CLI given at session start; pass its path in every brief.

## 1. Project and domain

- A new directory with `git init` (ask where if the user did not say), first commit with a README stub.
  `af task start "<product name>" --kind product --no-branch`.
- Right away, 2-3 **researcher** agents in parallel on different areas of the domain (e.g. "workflows and
  roles", "data, laws and privacy", "integrations and public systems"), with what the user said. Use their
  findings in the first round.

## 2. Interview (aifactory:interview)

Rounds over the design tree: purpose and users; first-version scope (the flows as a multiple choice, with what
research found the domain expects); data and rules; look and language; constraints (privacy, laws,
integrations — usually simulated in the demo); demo data and accounts; **where the product goes** (its own
server, shared hosting with a database, a container host, a managed platform, desktop or phone; the
recommendation follows from the constraints, e.g. health data → hosting in the EU or the client's own server).
Settle terms into `GLOSSARY.md` as they resolve; ADRs only for decisions that qualify.

## 3. Spec and plan

- `docs/PRODUCT.md`, `docs/SPEC.md` (acceptance criteria as Given/When/Then), `GLOSSARY.md`, ADRs. Commit.
- **Deploy target** recorded in an ADR; it shapes the stack (shared hosting means what that hosting runs; a
  server means a service and an install script; a container host means an image).
- **Stack**: the simplest that runs as one process with a file database so the demo needs nothing else, unless
  the target asks otherwise. Choose for the idea and say why; whatever you pick, provide scripts for dev, build,
  start, test, lint, typecheck and seed, migrations at startup and a seed with realistic data.
- **Design**: load the frontend-design skill when installed and write `docs/DESIGN.md` from the subject and
  its users (palette with named hex values, typefaces and scale, layout with ASCII wireframes of the main
  screens, components, principles); review it against generic template looks and revise. The user's own visual
  directions always win.
- The **planner** agent turns the spec into `docs/PLAN.md`: slice 0 is the foundation, built first and alone
  (scaffold, data model with migrations and seed, auth and roles, design tokens, layout and navigation, test
  setup); then vertical slices (one flow end to end each), marked parallel when they share no files.
- Show the user the plan with a rough size; wait for their go. `af ledger init --file <acceptance criteria>`,
  `af task status building`.

## 4. Build

- A **builder** for slice 0; read its report, `af checks run --quiet`, fix small issues yourself, commit.
- Then the independent slices together (builders with `isolation: worktree`), merge them in order, then the
  dependent ones. Each brief: the slice from PLAN.md, its criteria, the files it owns, the conventions slice 0
  set (paths, components, data access, test style), the commands that prove it.
- After each merge round: `af checks run --quiet`; on conflicts or failures fix, or send a fix slice.

## 5. Verify and review

- aifactory:demo: seed, run, screenshots of every main page on desktop and phone, every flow of the spec with
  recorded commands; fix what looks wrong.
- Configuration through environment variables with an `.env.example` (never real secrets).
- aifactory:review (security focus when there are accounts or personal data), fixes, claims in the ledger,
  `af ledger check`.
- Tell the user what they can do, how to try it (URL, demo accounts, the first things to try), the decisions
  and who took them, the ledger summary and what is still open; leave the demo running if they want to try it.
