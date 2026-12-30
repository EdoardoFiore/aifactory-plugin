#!/usr/bin/env python3
"""PreToolUse guard of the aifactory plugin.

- secret files (.env and variants, private keys, credential files) are not read, edited or printed: their
  values would reach the model and the transcript. Templates (.env.example, .sample, .template) are fine, and
  so is test-only material: .env.test/.testing/.ci/.e2e, anything under a `.af-env/` directory (where the
  environment skill puts generated test credentials and certificates), and the paths or globs the project
  lists in `.claude/aifactory.json` as `test_env_files`.
- no force-push of the default branch.

Commits, merges and pushes are otherwise Claude Code's usual behaviour (and its permission prompts).

A guard, not a sandbox: it reads the command text. Any error lets the call through.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

NOT_SECRET = r"(?!example\b|sample\b|template\b|dist\b|defaults?\b|test\b|testing\b|ci\b|e2e\b)"
SECRET_NAME = re.compile(
    rf"(^|/)(\.env(\.{NOT_SECRET}[\w.-]+)?|\.envrc|\.netrc|\.pgpass|\.npmrc|"
    r"\.pypirc|credentials(\.json)?|secrets?\.(ya?ml|json|toml)|service[-_]account[\w-]*\.json|"
    r"id_(rsa|dsa|ecdsa|ed25519)|[\w.-]+\.(pem|p12|pfx|keystore|jks))$", re.I)
SECRET_IN_CMD = re.compile(
    rf"(?<![\w.-])((?:[\w./~-]*/)?(?:\.env(?:\.{NOT_SECRET}[\w-]+)?|\.envrc|\.netrc|"
    r"\.pgpass|\.npmrc|\.pypirc|credentials\.json|secrets?\.(?:ya?ml|json|toml)|id_(?:rsa|dsa|ecdsa|ed25519)(?!\.pub)|"
    r"[\w-]+\.(?:pem|p12|pfx|keystore|jks)))(?![\w.-])", re.I)
TEST_DIR = ".af-env"
HARMLESS = re.compile(r"^\s*(ls|test|\[|stat|git (status|check-ignore|ls-files|add|rm|mv)|touch|rm|chmod|mkdir)\b")


def out(decision: str, reason: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                             "permissionDecisionReason": reason}}))
    sys.exit(0)


def git(cwd: str, *args: str) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10)
    return p.stdout.strip() if p.returncode == 0 else ""


def default_branch(cwd: str) -> str:
    ref = git(cwd, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if ref:
        return ref.rsplit("/", 1)[-1]
    for b in ("main", "master"):
        if git(cwd, "rev-parse", "--verify", "--quiet", f"refs/heads/{b}"):
            return b
    return ""


def test_material(path: str, cwd: str) -> bool:
    """Test-only material: under a `.af-env/` directory, or listed in `.claude/aifactory.json` as
    `test_env_files` (paths or globs relative to the repository root)."""
    if f"/{TEST_DIR}/" in f"/{path}" or path.startswith(f"{TEST_DIR}/"):
        return True
    top = git(cwd, "rev-parse", "--show-toplevel")
    if not top:
        return False
    try:
        cfg = json.loads((Path(top) / ".claude" / "aifactory.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    pats = [str(x) for x in cfg.get("test_env_files") or [] if str(x).strip()]
    if not pats:
        return False
    p = Path(path) if Path(path).is_absolute() else (Path(cwd) / path)
    try:
        rel = p.resolve().relative_to(Path(top).resolve()).as_posix()
    except ValueError:
        return False
    import fnmatch
    return any(rel == x or fnmatch.fnmatch(rel, x) for x in pats)


HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)


def without_heredocs(cmd: str) -> str:
    """The command without the bodies of its heredocs: text written to a file (docs that mention a dotenv
    file, a script) is not a read of a secret."""
    return HEREDOC.sub(lambda m: f"<<{m.group(2)}{m.group(3)}", cmd)


def check_bash(cmd: str, cwd: str) -> None:
    hits = [m.group(1) for m in SECRET_IN_CMD.finditer(without_heredocs(cmd))]
    if hits and not HARMLESS.match(cmd) and not all(test_material(h, cwd) for h in hits):
        out("deny", "aifactory: this command would read a secret file into the conversation. Secrets never reach "
                    "the model: ask the user to set or check the value, or read a template (.env.example).")
    for seg in re.split(r"&&|\|\||;|\|", cmd):
        if re.search(r"\bgit\s+(?:-C\s+\S+\s+)?push\b", seg) and re.search(r"(\s-f\b|--force\b|--force-with-lease\b|\s\+\S)", seg):
            base = default_branch(cwd)
            cur = git(cwd, "branch", "--show-current")
            if base and (re.search(rf"[\s:+]{re.escape(base)}\b", seg) or (cur == base and len(seg.split()) <= 5)):
                out("deny", f"aifactory: no force-push of the default branch ({base}). Ask the user to do it.")


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    tool = data.get("tool_name") or ""
    inp = data.get("tool_input") or {}
    cwd = data.get("cwd") or "."
    if tool == "Bash":
        check_bash(str(inp.get("command") or ""), cwd)
    elif tool in ("Read", "Edit", "MultiEdit", "NotebookEdit"):
        path = str(inp.get("file_path") or inp.get("notebook_path") or "")
        if path and SECRET_NAME.search(path) and not test_material(path, cwd):
            out("deny", f"aifactory: {Path(path).name} looks like a secret file; its values must not reach the model. "
                        "Ask the user to edit it, or work on the template (.env.example).")
    elif tool == "Grep":
        target = f"{inp.get('path') or ''} {inp.get('glob') or ''}"
        gpath = str(inp.get("path") or "")
        if (SECRET_NAME.search(gpath) and not test_material(gpath, cwd)) or \
                re.search(r"\.env\b(?!\.(example|sample|template|test|testing|ci|e2e)\b)", str(inp.get("glob") or "")):
            out("deny", f"aifactory: searching {target.strip()} would print secret values.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - a broken guard must never block work
        pass
