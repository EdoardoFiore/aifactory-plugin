---
name: environment
description: Set up a disposable test environment for what the code talks to — a directory (LDAP or a fake Active Directory domain), a database, mail, object storage, an external API, SSO, a queue, an SSH host — with test-only credentials, prove the connection with recorded commands, and remove it afterwards. Works with or without Docker. Use when a feature or a test needs a system that is not there, or when the user asks for a test or demo environment.
---

# Disposable test environments

`af` is the aifactory CLI given at session start. Claude Code's own abilities all apply (running processes,
installing tools, background tasks, the browser, containers when there are any): this skill adds the method.

## Rules

- **Never production.** No real accounts, hosts, tenants or credentials. If the user gives a real endpoint, ask
  whether it is a disposable test system before touching it; writes go only to systems the user declared
  disposable.
- **Test-only credentials**, generated (`python3 -c "import secrets; print(secrets.token_urlsafe(18))"`, or a
  complexity-compliant one where the service requires it) and kept under `.af-env/<name>/` in the repository.
  Keep that directory out of git without touching the project's .gitignore:
  `grep -qx '.af-env/' "$(git rev-parse --git-common-dir)/info/exclude" || echo '.af-env/' >> "$(git rev-parse --git-common-dir)/info/exclude"`.
  The aifactory secret guard lets you read `.af-env/` and `.env.test`/`.env.ci`/`.env.e2e`; real secret files stay
  closed.
- **Local and quiet**: bind to 127.0.0.1, data under `.af-env/<name>/`, no ports opened to the network.
- **Recorded and removed**: every environment is recorded with the command that removes it, and removed when the
  work is done unless the user wants it kept (say so and how to remove it later).
- **Honest fidelity**: a fake proves what it implements. Say what it cannot prove, and in the ledger note the
  fake a proof ran against; behaviour only the real system can show becomes DECLARED ("verificare su un AD
  reale: criteri di password, gruppi annidati").

## Choose the lightest option that proves the requirement

Go down the list and stop at the first option that proves what the requirement needs; no machine needs Docker
for this skill.


1. **What the project already has**: its test fixtures and fakes, a docker-compose or devcontainer for
   development, testcontainers in its tests, the `services:` of its CI workflow (the systems it is really tested
   against), Makefile or script targets. Use those first, the way the project does.
2. **In-process fakes and libraries** in the project's language, started by the tests themselves: fastest, no
   install, no ports to manage. Good for logic and error handling; weak on protocol details.
3. **A local process**: a binary or package already on the machine, or installable without root into a project
   folder (pip, npm, go install, a single static binary), started in the background (Bash `run_in_background`)
   with its data in `.af-env/<name>/`.
4. **A container** only when the tiers above cannot prove the requirement (a real AD domain with Kerberos, the
   exact database engine the project ships with when it is not installed) — say why in one line — and when
   Docker or Podman is available and the sandbox allows it. Most tests need no container. Label everything with
   `$(af env label)` (`docker run $(af env label) …`; in compose files add the label under `labels:`) so
   `af env down --all` finds leftovers. If the sandbox blocks the container engine, ask the user to allow it for
   these commands rather than turning the sandbox off.
5. **A VM or a remote disposable server** only when the user provides one, for what nothing local reproduces
   (a real Windows domain controller, a vendor appliance).

`services.md` next to this file lists options per kind of system, for each tier. Check that a tool is still
maintained (last release, docs) before relying on it.

## Steps

1. Say in two or three lines what you will set up, at which tier, and what it will not prove. Ask only if the
   choice changes what can be verified (e.g. "LDAP finto in memoria, oppure un vero Samba AD DC in container?").
2. Create it: config and seed data in `.af-env/<name>/` (users, groups, tables, buckets, mailboxes the tests
   need, with realistic but fake values).
3. Record it at once: `af env add <name> --down "<command that removes it>" --note "<what, no secrets>"
   --url ldap://127.0.0.1:3389` (a background process: `--down "kill <pid>"`; a container: `docker rm -f <name>`;
   compose: `docker compose -p <project> -f <file> down -v`; always also `rm -rf .af-env/<name>`).
4. Wait until it is ready (poll the port or a health command), then prove the connection with a recorded command:
   `af run -- <client check>` (an `ldapsearch`, `psql -c 'select 1'`, a curl, or better the project's own
   connection code or test). Those `cmd:N` are the ledger's proof.
5. Point the application at it through test configuration (`.env.test` or the project's mechanism), never by
   editing real configuration.
6. When done: `af env down <name>` (or `--all`), and check `af env list` is empty. At session start the plugin
   reminds you of environments still recorded.
