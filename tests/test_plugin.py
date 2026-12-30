"""The aifactory Claude Code plugin: af CLI (tasks, evidence, checks, ledger, review) and its hooks."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parent.parent
AF = PLUGIN / "scripts" / "af.py"
HOOKS = PLUGIN / "hooks"


def sh(cwd: Path, *args: str, ok: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
    if ok:
        assert p.returncode == 0, p.stdout + p.stderr
    return p


def af(cwd: Path, *args: str, ok: bool | None = True) -> subprocess.CompletedProcess:
    p = sh(cwd, sys.executable, str(AF), *args, ok=False)
    if ok is True:
        assert p.returncode == 0, p.stdout + p.stderr
    return p


def hook(name: str, data: dict) -> dict:
    p = subprocess.run([sys.executable, str(HOOKS / name)], input=json.dumps(data), capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout) if p.stdout.strip() else {}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "proj"
    r.mkdir()
    sh(r, "git", "init", "-q", "-b", "main")
    (r / "app.py").write_text("def add(a, b):\n    return a + b\n")
    (r / ".claude").mkdir()
    (r / ".claude" / "aifactory.json").write_text(json.dumps({"checks": [
        {"name": "test", "cmd": f"{sys.executable} -c \"import app; assert app.add(2, 2) == 4; print('test_add ok')\""}]}))
    sh(r, "git", "add", "-A")
    sh(r, "git", "commit", "-qm", "init")
    return r


def test_task_and_ledger(repo: Path) -> None:
    out = af(repo, "task", "start", "Add subtraction").stdout
    assert "af/add-subtraction" in out
    af(repo, "task", "status", "building")
    af(repo, "ledger", "init", "sub(5, 3) returns 2", "README documents sub")
    (repo / "app.py").write_text("def add(a, b):\n    return a + b\n\n\ndef sub(a, b):\n    return a - b\n")
    (repo / "README.md").write_text("`sub(a, b)` subtracts.\n")
    run = af(repo, "run", "--", sys.executable, "-c", "'import app; assert app.sub(5, 3) == 2'")
    assert "[cmd 1] [exit 0]" in run.stdout
    af(repo, "checks", "run", "--quiet")
    af(repo, "ledger", "claim", "R1", "BUILT", "-e", "cmd:1", "-e", "test:test_add")
    af(repo, "ledger", "claim", "R2", "BUILT", "--kind", "exists", "-e", "file:README.md")
    chk = af(repo, "ledger", "check")
    assert "requirements 2/2 proved" in chk.stdout

    # an edit after the proof makes it stale: the clause goes back to OPEN
    (repo / "app.py").write_text((repo / "app.py").read_text() + "\n# note\n")
    chk = af(repo, "ledger", "check", ok=None)
    assert chk.returncode == 2 and "ran before the code last changed" in chk.stdout
    # the Stop hook asks for a ledger check only when the code changed since the last one
    assert hook("stop.py", {"cwd": str(repo)}) == {}
    (repo / "app.py").write_text((repo / "app.py").read_text() + "# more\n")
    assert hook("stop.py", {"cwd": str(repo)}).get("decision") == "block"
    assert hook("stop.py", {"cwd": str(repo), "stop_hook_active": True}) == {}

    af(repo, "run", "--", sys.executable, "-c", "'import app; assert app.sub(5, 3) == 2'")
    sh(repo, "git", "add", "-A")
    sh(repo, "git", "commit", "-qm", "feat: sub")
    af(repo, "checks", "run", "--quiet")
    af(repo, "run", "--", sys.executable, "-c", "'import app; assert app.sub(5, 3) == 2'")
    af(repo, "ledger", "claim", "R1", "BUILT", "-e", "cmd:3")
    assert "requirements 2/2 proved" in af(repo, "ledger", "check").stdout
    af(repo, "review", "--verdict", "pass", "--summary", "0 findings")
    assert "review: pass" in af(repo, "task", "show").stdout
    assert af(repo, "deliver", ok=None).returncode == 2  # no delivery command: merging is Claude Code's usual work


def test_claims_without_proof(repo: Path) -> None:
    af(repo, "task", "start", "x", "--no-branch")
    af(repo, "ledger", "init", "it works", "it uses the default port", "the API key")
    af(repo, "ledger", "claim", "R1", "BUILT", "-e", "cmd:7", "-e", "file:app.py")
    af(repo, "ledger", "claim", "R2", "DEFAULTED")
    af(repo, "ledger", "claim", "R3", "DECLARED", "--note", "the user's account key")
    out = af(repo, "ledger", "check", ok=None).stdout
    assert "R1. it works: **OPEN**" in out and "never run here" in out
    assert "R2. it uses the default port: **OPEN**" in out
    assert "R3. the API key: **DECLARED**" in out
    (repo / "app.py").write_text("x = 1\n")
    af(repo, "ledger", "claim", "R1", "BUILT", "-e", "file:app.py")
    assert "R1. it works: **WRITTEN**" in af(repo, "ledger", "check", ok=None).stdout


def test_checks_detected_from_manifests(tmp_path: Path) -> None:
    r = tmp_path / "web"
    r.mkdir()
    sh(r, "git", "init", "-q")
    (r / "package.json").write_text(json.dumps({"scripts": {"test": "vitest run", "lint": "eslint ."}}))
    out = af(r, "checks", "list").stdout
    assert "lint: `npm run lint`" in out and "test: `npm test`" in out


def test_ci_without_pyyaml(tmp_path: Path) -> None:
    sys.path.insert(0, str(PLUGIN / "scripts"))
    import detect
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "ci.yml").write_text("on: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n"
                               "      - uses: actions/checkout@v4\n      - run: npm ci\n"
                               "      - name: checks\n        working-directory: web\n        run: |\n"
                               "          npm run lint\n          npm test\n")
    steps = detect._mini_ci(tmp_path)
    assert [(s["job"], s["cmd"], s["dir"]) for s in steps] == [
        ("test", "npm ci", ""), ("test", "npm run lint", "web"), ("test", "npm test", "web")]


def test_guard(repo: Path) -> None:
    def deny(tool: str, inp: dict) -> bool:
        res = hook("guard.py", {"tool_name": tool, "tool_input": inp, "cwd": str(repo)})
        return res.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    assert deny("Read", {"file_path": str(repo / ".env")})
    assert deny("Read", {"file_path": str(repo / ".env.production")})
    assert not deny("Read", {"file_path": str(repo / ".env.example")})
    assert deny("Read", {"file_path": "/home/u/.ssh/id_ed25519"})
    assert not deny("Read", {"file_path": "/home/u/.ssh/id_ed25519.pub"})
    assert deny("Bash", {"command": "cat .env | grep KEY"})
    assert not deny("Bash", {"command": "cp .env.example .env.example.bak"})
    assert not deny("Bash", {"command": "ls -la .env"})
    assert deny("Bash", {"command": "git push --force origin main"})
    # commits, merges and pushes are Claude Code's usual behaviour, with or without a task
    assert not deny("Bash", {"command": "git commit -m x"})
    af(repo, "task", "start", "feature")
    assert not deny("Bash", {"command": "git checkout main && git merge af/feature"})
    assert not deny("Bash", {"command": "git push origin HEAD:main"})
    # text written through a heredoc is not a read of a secret file
    assert not deny("Bash", {"command": "cat > README.md <<'EOF'\nnever commit .env files\nEOF"})
    assert deny("Bash", {"command": "cat > out.txt <<'EOF'\nx\nEOF\ncat .env"})


def test_guard_allows_test_material(repo: Path) -> None:
    def deny(tool: str, inp: dict) -> bool:
        res = hook("guard.py", {"tool_name": tool, "tool_input": inp, "cwd": str(repo)})
        return res.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    assert not deny("Read", {"file_path": str(repo / ".env.test")})
    assert not deny("Read", {"file_path": str(repo / ".env.ci")})
    assert deny("Read", {"file_path": str(repo / ".env.local")})
    assert not deny("Read", {"file_path": str(repo / ".af-env" / "ldap" / "ca.pem")})
    assert not deny("Bash", {"command": "cat .af-env/ldap/admin.env"})
    assert not deny("Bash", {"command": "openssl x509 -in .af-env/ldap/server.pem -noout -subject"})
    assert deny("Bash", {"command": "cat .af-env/ldap/x.pem config/prod.pem"})
    assert deny("Read", {"file_path": str(repo / "config" / "ldap.pem")})
    (repo / ".claude" / "aifactory.json").write_text(json.dumps({"test_env_files": ["config/ldap*.pem"]}))
    assert not deny("Read", {"file_path": str(repo / "config" / "ldap.pem")})
    assert not deny("Bash", {"command": "openssl x509 -in config/ldap.pem -noout"})
    assert deny("Read", {"file_path": str(repo / "config" / "prod.pem")})


def test_env_without_docker(repo: Path) -> None:
    af(repo, "env", "add", "fake-smtp", "--down", "rm -rf .af-env/fake-smtp", "--note", "SMTP stand-in",
       "--url", "smtp://127.0.0.1:1025")
    (repo / ".af-env" / "fake-smtp").mkdir(parents=True)
    listed = af(repo, "env", "list").stdout
    assert "fake-smtp" in listed and "smtp://127.0.0.1:1025" in listed
    ctx = hook("session.py", {"cwd": str(repo)})["hookSpecificOutput"]["additionalContext"]
    assert "Test environments still recorded here: fake-smtp" in ctx
    af(repo, "env", "add", "broken", "--down", "exit 3")
    assert af(repo, "env", "down", "--all", ok=None).returncode == 1  # a failed removal stays recorded
    assert not (repo / ".af-env" / "fake-smtp").exists()
    listed = af(repo, "env", "list").stdout
    assert "broken" in listed and "fake-smtp" not in listed
    assert af(repo, "env", "label").stdout.startswith("--label aifactory.env=proj-")


def test_session_context(repo: Path) -> None:
    ctx = hook("session.py", {"cwd": str(repo)})["hookSpecificOutput"]["additionalContext"]
    assert str(AF) in ctx and "Open task" not in ctx
    af(repo, "task", "start", "Resume me")
    ctx = hook("session.py", {"cwd": str(repo)})["hookSpecificOutput"]["additionalContext"]
    assert "Open task here: task «Resume me»" in ctx


def test_manifests_are_valid() -> None:
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["name"] == "aifactory"
    market = json.loads((PLUGIN / ".claude-plugin" / "marketplace.json").read_text())
    assert market["plugins"][0]["source"] == "./"
    assert not (PLUGIN / "skills" / "deliver").exists()
    hooks = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
    for ev in hooks.values():
        for h in ev:
            for c in h["hooks"]:
                script = c["command"].split("/hooks/")[1].rstrip('"')
                assert (HOOKS / script).is_file()
    for skill in (PLUGIN / "skills").glob("*/SKILL.md"):
        head = skill.read_text().split("---")[1]
        assert f"name: {skill.parent.name}" in head and "description:" in head
