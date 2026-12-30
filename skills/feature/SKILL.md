---
name: feature
description: Make a change on an existing project (feature, content update, refactor) the way its maintainers would, everywhere it reaches — plan, slices built by builder agents, checks, requirements with proof, independent review. Use when the user wants a feature, change or refactor built and verified on an existing project; not for questions, explanations, experiments or quick tries.
---

# A change on an existing project

This skill adds method, it does not replace anything: every Claude Code ability (tools, agents, background
work, browser, containers, the user's own instructions) still applies, and the user's wishes win over any step.

`af` is the aifactory CLI given at session start (`python3 …/scripts/af.py`, also `$AF`). Pass its full path in
every agent brief.

1. **Learn the project**: README, CLAUDE.md or AGENTS.md, docs/, GLOSSARY.md, docs/adr/, the CI workflow (the
   real commands), the manifests, the structure. On a large codebase let the Explore agent find things.
2. `af task start "<the request in a few words>"` (branch `af/<slug>` from the current branch). For parallel
   work on the same repository use a worktree instead (`claude --worktree`, or EnterWorktree) and start the task
   there.
3. **Map the reach**: every place the request touches (code, pages, docs, metadata, configuration, tests,
   examples, translations). For facts (names, versions, prices) grep the whole repository for every old term;
   the change is done when none is left that should change.
4. **Ask** what you cannot decide (aifactory:interview, short; AskUserQuestion with a recommended option first).
   Facts are looked up — by you or the researcher agent — never asked.
5. **Baseline**: `af checks list`, `af checks run --quiet` on the unchanged tree (a check that already fails is
   not yours to hide: tell the user). For UI work, screenshots of the pages you will touch (aifactory:demo).
6. **Plan**: anything beyond a one-file change goes to the planner agent (opus) with the request, the decisions
   and what you learned; save its plan as `docs/PLAN.md` or the place the project uses, and show the user the
   slices and criteria. In plan mode or when the user asked to approve plans, wait for their yes.
   Then `af ledger init --file <criteria>` (one clause per acceptance criterion) and `af task status building`.
7. **Build**: one builder agent (sonnet) per slice, with the slice text, the files it owns, the conventions,
   the commands that prove it and the af path. Slices that share no files run in parallel (Agent tool with
   `isolation: worktree`), the rest in order. UI work: the brief asks to follow docs/DESIGN.md or the existing
   design, and to load the frontend-design skill when installed. Read each report; check their `cmd:N`
   claims are in your worktree (evidence recorded in another worktree must be re-run here after merging).
8. **Verify**: `af checks run --quiet` on the merged result, the behaviours with recorded commands
   (`af run -- …`), UI with aifactory:demo next to the baseline, docs updated with the code. Claim each clause
   (`af ledger claim`), `af ledger check`.
9. aifactory:review. Then tell the user what changed, how to try it, the choices you made (DEFAULTED items
   with their default), the ledger summary and what is still open — from `af ledger check`, not from memory.

Keep the existing design, wording and structure unless the request is about them. Spend wisely: you
orchestrate and decide, the builders write; the reviewer is the second opinion.
