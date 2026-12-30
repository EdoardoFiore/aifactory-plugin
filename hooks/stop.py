#!/usr/bin/env python3
"""Stop hook of the aifactory plugin: while a task is being built, a turn that changed the code since the
last ledger check ends only after the ledger has been checked again, so what is proved and what is still
open is said with current evidence. Once per stop (stop_hook_active), silent everywhere else."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


def main() -> None:
    data = json.load(sys.stdin)
    if data.get("stop_hook_active"):
        return
    import af
    cwd = data.get("cwd") or "."
    if not af.git("rev-parse", "--absolute-git-dir", cwd=cwd):
        return
    task = af.load("task.json", cwd=cwd) or {}
    if task.get("status") != "building":
        return
    led = af.load("ledger.json", cwd=cwd)
    if not led or not led.get("clauses"):
        return
    if led.get("checked_fp") == af.fingerprint(cwd):
        return
    print(json.dumps({"decision": "block", "reason": (
        "aifactory: the code changed since the requirements ledger was last checked. Before ending the turn run "
        "`af.py ledger check` (re-run `af.py checks run` or the proving commands first if their results are stale), "
        "then tell the user in one or two lines what is proved and what is still open.")}))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - never block on an internal error
        pass
