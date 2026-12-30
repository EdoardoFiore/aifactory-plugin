---
name: onboard
description: Learn an existing repository and write the knowledge future sessions need (CLAUDE.md or AGENTS.md: purpose, structure, commands, conventions, traps) and the project's checks for the af CLI. Use the first time you work on a repository, or when the user asks to onboard or document one.
---

# Onboarding a repository

Goal: a session that reads your output can make a correct change in this codebase without re-reading it.
`af` is the aifactory CLI given at session start.

1. **Commands**: `af detect` and `af checks list` (from the CI and the manifests). Run `af checks run --quiet`
   (install dependencies first if needed, inside the sandbox). If the detected commands are wrong or
   incomplete, write `.claude/aifactory.json`:
   `{"checks": [{"name": "test", "cmd": "…", "dir": "."}], "install": "…"}` (`extra_checks` adds to the detected
   ones instead of replacing them). Ask the user before committing it.
2. **Read cheaply**: entry files and public interfaces first, then who uses them; configuration and schemas
   whole; implementation files skimmed. Stop when you can fill the sections below. On a large repository use
   the Explore agent per area.
3. **Write** (or update) the project's CLAUDE.md — or AGENTS.md if the project uses that — with only what is
   true of this project and not obvious from the code:
   - purpose and boundaries (who calls it, which external services);
   - layout (one line per important directory), entry points, data (models, storage, migrations);
   - commands (install, run, test, lint, typecheck, build), exactly as they work;
   - conventions actually used, citing one file for each (errors, logging, config, naming, tests);
   - security-relevant code (auth, permissions, input parsing, secrets, payments, multi-tenancy);
   - traps ("tests need DATABASE_URL; use the fixture in tests/conftest.py").
   Imperative and short. Facts cite a path; inferences say "inferred". No generic advice.
4. Show the user the diff and ask before committing it.
