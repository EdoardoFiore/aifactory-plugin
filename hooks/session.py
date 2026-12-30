#!/usr/bin/env python3
"""SessionStart hook of the aifactory plugin: tells the session where the `af` CLI is and, when a task is
open in this worktree, its state (a resumed session continues where the last one stopped)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AF = ROOT / "scripts" / "af.py"
sys.path.insert(0, str(ROOT / "scripts"))


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        data = {}
    cwd = data.get("cwd") or os.getcwd()
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if env_file:
        try:
            with open(env_file, "a", encoding="utf-8") as f:
                f.write(f"export AF='python3 {AF}'\n")
        except OSError:
            pass
    lines = [f"aifactory: CLI `python3 {AF}` (also `$AF`): tasks, recorded commands, checks, requirements ledger, "
             "review, test environments. Workflows: aifactory:feature, :issue, :quick, :new-product, :review, "
             ":environment."]
    try:
        import af
        if af.git("rev-parse", "--absolute-git-dir", cwd=cwd):
            task = af.load("task.json", cwd=cwd) or {}
            if task and task.get("status") != "closed":
                os.chdir(cwd)
                lines.append("Open task here: " + af.task_summary(task).replace("\n", " · ") +
                             f". Continue with aifactory:{'issue' if task.get('kind') == 'issue' else 'feature'}"
                             " from the step its status implies; LEDGER.md is in `af.py where`.")
            envs = af.load("envs.json", {}, cwd=cwd) or {}
            if envs:
                lines.append("Test environments still recorded here: " + ", ".join(sorted(envs)) +
                             " (`af.py env list`; remove with `af.py env down <name>` when no longer needed).")
    except Exception:  # noqa: BLE001 - context only
        pass
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(lines)}}))


if __name__ == "__main__":
    main()
