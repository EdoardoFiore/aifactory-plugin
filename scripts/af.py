#!/usr/bin/env python3
"""aifactory CLI for Claude Code sessions: tasks, commands as evidence, the project's checks, the
requirements ledger and review records.

State lives inside the repository's git directory (`<git-dir>/aifactory/`), one per worktree, so it is never
committed and every worktree has its own. Evidence is tied to a fingerprint of the working tree (HEAD, the
diff against it, untracked files): a result recorded before the code changed is stale and proves nothing.

Standard library only (Python 3.9+). Run `af.py --help`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

STATES = ("OPEN", "BUILT", "WRITTEN", "DEFAULTED", "DECLARED")
LABEL = {"OPEN": "open", "BUILT": "done, with proof", "WRITTEN": "written, not observed",
         "DEFAULTED": "default chosen", "DECLARED": "needs the user"}
ORDER = ("lint_command", "typecheck_command", "test_command", "build_command")
CHECK_LABEL = {"lint_command": "lint", "typecheck_command": "typecheck", "test_command": "test",
               "build_command": "build"}
TAIL = 4000


# -- git and state ---------------------------------------------------------------------------------
def git(*args: str, cwd: str | Path | None = None, check: bool = False, inp: bytes | None = None) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, input=inp)
    if check and p.returncode:
        raise SystemExit(f"git {' '.join(args)}: {p.stderr.decode(errors='replace').strip()}")
    return p.stdout.decode(errors="replace").strip() if p.returncode == 0 else ""


def repo_root(cwd: str | Path | None = None) -> Path:
    top = git("rev-parse", "--show-toplevel", cwd=cwd)
    if not top:
        raise SystemExit("not inside a git repository")
    return Path(top)


def state_dir(cwd: str | Path | None = None) -> Path:
    gd = git("rev-parse", "--absolute-git-dir", cwd=cwd)
    if not gd:
        raise SystemExit("not inside a git repository")
    d = Path(gd) / "aifactory"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load(name: str, default: Any = None, cwd: str | Path | None = None) -> Any:
    try:
        return json.loads((state_dir(cwd) / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(name: str, data: Any, cwd: str | Path | None = None) -> Path:
    p = state_dir(cwd) / name
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)
    return p


def head(cwd: str | Path | None = None) -> str:
    return git("rev-parse", "HEAD", cwd=cwd) or "none"


def branch(cwd: str | Path | None = None) -> str:
    return git("branch", "--show-current", cwd=cwd)


def default_branch(cwd: str | Path | None = None) -> str:
    ref = git("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD", cwd=cwd)
    if ref:
        return ref.rsplit("/", 1)[-1]
    for b in ("main", "master", "trunk", "develop"):
        if git("rev-parse", "--verify", "--quiet", f"refs/heads/{b}", cwd=cwd):
            return b
    return branch(cwd) or "main"


def fingerprint(cwd: str | Path | None = None) -> str:
    """The state of the working tree: HEAD, tracked changes against it, untracked files not ignored."""
    root = repo_root(cwd)
    h = hashlib.sha1()
    h.update(head(root).encode())
    p = subprocess.run(["git", "diff", "HEAD", "--binary"], cwd=root, capture_output=True)
    if p.returncode:  # no commit yet
        p = subprocess.run(["git", "diff", "--cached", "--binary"], cwd=root, capture_output=True)
    h.update(p.stdout)
    others = git("ls-files", "--others", "--exclude-standard", "-z", cwd=root)
    for rel in sorted(x for x in others.split("\0") if x)[:5000]:
        h.update(rel.encode())
        try:
            with open(root / rel, "rb") as f:
                h.update(hashlib.sha1(f.read(4_000_000)).digest())
        except OSError:
            pass
    return h.hexdigest()[:16]


def dirty(cwd: str | Path | None = None) -> list[str]:
    return [line for line in git("status", "--porcelain", cwd=cwd).splitlines() if line.strip()]


def changed_files(base: str, cwd: str | Path | None = None) -> set[str]:
    files = set(git("diff", "--name-only", base, cwd=cwd).splitlines()) if base and base != "none" else set()
    files |= set(git("diff", "--name-only", "HEAD", cwd=cwd).splitlines())
    files |= {x for x in git("ls-files", "--others", "--exclude-standard", cwd=cwd).splitlines()}
    return {f for f in files if f}


def slug(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return "-".join(s.split("-")[:5])[:40] or "task"


# -- running commands --------------------------------------------------------------------------------
def execute(cmd: str, cwd: Path, timeout: int, env_extra: dict[str, str] | None = None,
            echo: bool = True) -> dict[str, Any]:
    env = {**os.environ, **(env_extra or {})}
    t0 = time.time()
    chunks: list[str] = []
    timed_out = False
    p = subprocess.Popen(cmd, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         start_new_session=True, executable="/bin/bash")
    try:
        assert p.stdout is not None
        deadline = t0 + timeout
        for line in iter(p.stdout.readline, b""):
            text = line.decode(errors="replace")
            chunks.append(text)
            if echo:
                sys.stdout.write(text)
                sys.stdout.flush()
            if time.time() > deadline:
                raise subprocess.TimeoutExpired(cmd, timeout)
        p.wait(timeout=max(1, deadline - time.time()))
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(p.pid, 9)
        except OSError:
            pass
        p.wait()
    except KeyboardInterrupt:
        os.killpg(p.pid, 9)
        raise
    out = "".join(chunks)
    return {"code": p.returncode if not timed_out else None, "timed_out": timed_out,
            "seconds": round(time.time() - t0, 1), "output": out[-TAIL:]}


def cmd_run(a: argparse.Namespace) -> int:
    if not a.command:
        raise SystemExit("usage: af.py run [--label L] -- <command>")
    cmd = " ".join(a.command) if len(a.command) > 1 else a.command[0]
    root = repo_root()
    cwd = Path.cwd()
    res = execute(cmd, cwd, a.timeout)
    log = load("commands.json", []) or []
    n = len(log) + 1
    log.append({"n": n, "cmd": cmd[:500], "label": a.label or "", "dir": os.path.relpath(cwd, root),
                "fp": fingerprint(root), "head": head(root), "at": time.time(), **res})
    save("commands.json", log[-300:])
    status = "timed out" if res["timed_out"] else f"exit {res['code']}"
    print(f"\n[cmd {n}] [{status}] ({res['seconds']} s) — cite as cmd:{n}")
    return 124 if res["timed_out"] else int(res["code"] or 0)


# -- checks ----------------------------------------------------------------------------------------------
def project_config(root: Path) -> dict[str, Any]:
    for p in (root / ".claude" / "aifactory.json", root / ".aifactory.json"):
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except ValueError as e:
                raise SystemExit(f"{p}: invalid JSON ({e})")
    return {}


def detected(root: Path) -> dict[str, Any]:
    from detect import detect  # noqa: E402 - local module next to this file
    try:
        return detect(root)
    except Exception as e:  # noqa: BLE001 - detection is a suggestion, never a failure
        return {"suggestions": {}, "evidence": [], "notes": [f"detection failed: {e}"]}


def check_commands(root: Path) -> tuple[list[dict[str, str]], dict[str, Any], str]:
    """The checks of this project: `.claude/aifactory.json` (`checks`, `install`) wins over what the CI and
    the manifests suggest."""
    cfg = project_config(root)
    det = {} if cfg.get("checks") else detected(root)
    sug = det.get("suggestions") or {}
    out: list[dict[str, str]] = []
    if cfg.get("checks"):
        for c in cfg["checks"]:
            if isinstance(c, dict) and c.get("cmd"):
                out.append({"name": str(c.get("name") or c["cmd"])[:60], "cmd": str(c["cmd"]),
                            "dir": str(c.get("dir") or ".")})
    else:
        for k in ORDER:
            if sug.get(k):
                out.append({"name": CHECK_LABEL[k], "cmd": str(sug[k]), "dir": "."})
        for c in sug.get("components") or []:
            for k in ORDER:
                if c.get(k):
                    out.append({"name": f"{c.get('name') or c.get('dir')}:{CHECK_LABEL[k]}", "cmd": str(c[k]),
                                "dir": str(c.get("dir") or ".")})
    for c in cfg.get("extra_checks") or []:
        if isinstance(c, dict) and c.get("cmd"):
            out.append({"name": str(c.get("name") or "extra")[:60], "cmd": str(c["cmd"]), "dir": str(c.get("dir") or ".")})
    install = str(cfg.get("install") or sug.get("install_command") or "")
    seen, uniq = set(), []
    for c in out:
        if (c["cmd"], c["dir"]) not in seen:
            seen.add((c["cmd"], c["dir"]))
            uniq.append(c)
    return uniq, det, install


def cmd_checks(a: argparse.Namespace) -> int:
    root = repo_root()
    cmds, det, install = check_commands(root)
    if a.action == "list":
        src = "project config (.claude/aifactory.json)" if project_config(root).get("checks") else "CI and manifests"
        print(f"checks ({src}):")
        for c in cmds:
            print(f"- {c['name']}: `{c['cmd']}`" + (f" (in {c['dir']})" if c["dir"] not in (".", "") else ""))
        if not cmds:
            print("- none found: add them to .claude/aifactory.json as {\"checks\": [{\"name\": …, \"cmd\": …}]}")
        if install:
            print(f"install (not run by `checks run` unless --install): {install}")
        for e in det.get("evidence") or []:
            print(f"  evidence: {e}")
        for n in det.get("notes") or []:
            print(f"  note: {n}")
        return 0
    if a.only:
        cmds = [c for c in cmds if c["name"] in a.only]
        if not cmds:
            raise SystemExit(f"no check named {', '.join(a.only)}")
    if not cmds:
        print("no check command found: add them to .claude/aifactory.json ({\"checks\": [...]})")
        return 1
    results = load("checks.json", {}) or {}
    if a.install and install:
        print(f"== install: {install}")
        r = execute(install, root, a.timeout, {"CI": "1"}, echo=not a.quiet)
        if r["code"] != 0:
            print(r["output"][-1500:] if a.quiet else "")
            print("install FAILED: fix it before the checks")
            return 1
    ok_all = True
    lines = []
    for c in cmds:
        wd = root / c["dir"] if c["dir"] not in (".", "") else root
        print(f"== {c['name']}: {c['cmd']}")
        r = execute(c["cmd"], wd, a.timeout, {"CI": "1"}, echo=not a.quiet)
        ok = r["code"] == 0 and not r["timed_out"]
        ok_all &= ok
        results[c["name"]] = {"name": c["name"], "cmd": c["cmd"], "dir": c["dir"], "ok": ok, "fp": fingerprint(root),
                              "head": head(root), "at": time.time(), **r}
        if a.quiet and not ok:
            print(r["output"][-2500:])
        lines.append(f"- {c['name']}: {'pass' if ok else 'FAIL'} ({'timed out' if r['timed_out'] else 'exit ' + str(r['code'])}, "
                     f"{r['seconds']} s) — cite as check:{c['name']}")
    save("checks.json", results)
    print("\n" + "\n".join(lines))
    print("all checks passed" if ok_all else "CHECKS FAILED")
    return 0 if ok_all else 1


# -- tasks ---------------------------------------------------------------------------------------------
def cmd_task(a: argparse.Namespace) -> int:
    root = repo_root()
    task = load("task.json")
    if a.action == "start":
        if task and task.get("status") != "closed" and not a.force:
            print(f"a task is already open here: «{task['title']}» ({task['status']}). Use --force to replace it.")
            return 1
        base_branch = branch(root) or default_branch(root)
        new_branch = ""
        if not a.no_branch:
            new_branch = a.branch or f"af/{slug(a.title)}"
            if git("rev-parse", "--verify", "--quiet", f"refs/heads/{new_branch}", cwd=root):
                git("switch", new_branch, cwd=root, check=True)
            else:
                git("switch", "-c", new_branch, cwd=root, check=True)
        task = {"title": a.title, "kind": a.kind, "status": "planning", "base_branch": base_branch,
                "base": head(root), "branch": new_branch or base_branch, "started": time.time()}
        for f in ("ledger.json", "claims.json", "checks.json", "commands.json", "review.json"):
            p = state_dir() / f
            if p.exists():
                p.unlink()
        save("task.json", task)
        print(f"task «{a.title}» started on branch {task['branch']} (base {base_branch} @ {task['base'][:10]})")
        return 0
    if not task:
        print("no aifactory task in this worktree")
        return 1 if a.action != "show" else 0
    if a.action == "status":
        a.status = a.title or a.status
        if a.status not in ("planning", "building", "review", "closed"):
            raise SystemExit("status: planning, building, review or closed")
        task["status"] = a.status
        save("task.json", task)
        print(f"task status: {a.status}")
        return 0
    if a.action == "close":
        task["status"] = "closed"
        save("task.json", task)
        print("task closed")
        return 0
    print(task_summary(task))
    return 0


def task_summary(task: dict[str, Any]) -> str:
    lines = [f"task «{task['title']}» ({task.get('kind', 'feature')}): {task['status']} on {task['branch']}, "
             f"base {task['base_branch']} @ {str(task['base'])[:10]}"]
    led = load("ledger.json")
    if led and led.get("clauses"):
        res = evaluate(led, load("claims.json", {}) or {})
        lines.append(res["summary"])
    rv = load("review.json")
    if rv:
        lines.append(f"review: {rv['verdict']} on {rv['head'][:10]}" + (" (stale: code changed since)"
                                                                       if rv.get("fp") != fingerprint() else ""))
    return "\n".join(lines)


# -- ledger --------------------------------------------------------------------------------------------------
def evidence_index(root: Path, led: dict[str, Any]) -> dict[str, Any]:
    fp = fingerprint(root)
    idx: dict[str, Any] = {"check": {}, "cmd": {}, "texts": [], "files": changed_files(led.get("base", ""), root),
                           "fp": fp}
    for name, r in (load("checks.json", {}) or {}).items():
        idx["check"][name] = ("ok" if r.get("ok") else "failed") if r.get("fp") == fp else "stale"
        if r.get("ok") and r.get("fp") == fp:
            idx["texts"].append(str(r.get("output") or ""))
    for c in load("commands.json", []) or []:
        good = c.get("code") == 0 and not c.get("timed_out")
        idx["cmd"][str(c["n"])] = ("ok" if good else "failed") if c.get("fp") == fp else "stale"
        if good and c.get("fp") == fp:
            idx["texts"].append(str(c.get("output") or ""))
    return idx


def ref_ok(ref: str, idx: dict[str, Any]) -> tuple[bool, bool, str]:
    """(valid, observed, why not) for one evidence reference."""
    kind, _, val = ref.partition(":")
    kind, val = kind.strip().lower(), val.strip()
    if kind == "gate":
        kind = "check"
    if not val:
        return False, False, f"«{ref}» has no value"
    if kind in ("check", "cmd"):
        st = idx[kind].get(val)
        if st is None:
            return False, False, f"{kind} «{val}» was never run here"
        if st == "stale":
            return False, False, f"{kind} «{val}» ran before the code last changed: run it again"
        return (True, True, "") if st == "ok" else (False, False, f"{kind} «{val}» failed")
    if kind == "test":
        return (True, True, "") if any(val in t for t in idx["texts"]) else \
            (False, False, f"test «{val}» appears in no passing, current output")
    if kind == "file":
        v = val[2:] if val.startswith("./") else val
        return (True, False, "") if v in idx["files"] else (False, False, f"file «{val}» did not change in this task")
    return False, False, f"unknown evidence kind «{ref}» (use check:, cmd:, test:, file:)"


def evaluate(led: dict[str, Any], claims: dict[str, Any], root: Path | None = None) -> dict[str, Any]:
    root = root or repo_root()
    idx = evidence_index(root, led)
    rows = []
    for i, text in enumerate(led.get("clauses") or []):
        c = claims.get(f"R{i + 1}") or {}
        state = str(c.get("state") or "OPEN").upper()
        state = state if state in STATES else "OPEN"
        kind = "exists" if c.get("kind") == "exists" else "behaves"
        refs = [str(r) for r in c.get("evidence") or [] if str(r).strip()][:10]
        note = str(c.get("note") or "")[:500]
        problems: list[str] = []
        if state in ("BUILT", "WRITTEN"):
            good = [(r, *ref_ok(r, idx)) for r in refs]
            valid = [g for g in good if g[1]]
            problems = [g[3] for g in good if not g[1]]
            if not valid:
                state = "OPEN"
                problems.append("no valid proof")
            elif kind == "behaves" and not any(g[2] for g in valid):
                state = "WRITTEN"
            else:
                state = "BUILT"
            refs = [g[0] for g in valid]
        elif state == "DEFAULTED" and not note:
            state, problems = "OPEN", ["does not say which default"]
        elif state == "DECLARED" and not note:
            state, problems = "OPEN", ["does not say what the user must supply"]
        rows.append({"n": i + 1, "clause": text, "state": state, "kind": kind, "evidence": refs, "note": note,
                     "problems": problems})
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in STATES}
    done = counts["BUILT"] + counts["DEFAULTED"]
    extra = [f"{counts[s]} {LABEL[s]}" for s in ("WRITTEN", "OPEN", "DECLARED") if counts[s]]
    summary = (f"requirements {done}/{len(rows)} proved" + (f" ({', '.join(extra)})" if extra else "")) if rows \
        else "no requirements"
    return {"clauses": rows, "counts": counts, "done": done, "total": len(rows),
            "complete": bool(rows) and done == len(rows), "summary": summary, "fp": idx["fp"]}


def markdown(res: dict[str, Any], title: str) -> str:
    lines = [f"# Requirements{(' — ' + title) if title else ''}", "", res["summary"], ""]
    for r in res["clauses"]:
        tail = (" — proof: " + ", ".join(f"`{e}`" for e in r["evidence"])) if r["evidence"] else ""
        if r["note"]:
            tail += f" — {r['note']}"
        if r["problems"]:
            tail += " — ⚠ " + "; ".join(r["problems"])
        lines.append(f"- R{r['n']}. {r['clause']}: **{r['state']}** ({LABEL[r['state']]}){tail}")
    return "\n".join(lines) + "\n"


def cmd_ledger(a: argparse.Namespace) -> int:
    root = repo_root()
    task = load("task.json") or {}
    if a.action == "init":
        items = list(a.clauses or [])
        if a.file:
            items += [ln.strip().lstrip("-*0123456789.) ").strip() for ln in Path(a.file).read_text(encoding="utf-8").splitlines()]
        clauses: list[str] = []
        for x in items:
            s = " ".join(x.split())[:400]
            if s and s not in clauses:
                clauses.append(s)
        if not clauses:
            raise SystemExit("no clauses given")
        led = load("ledger.json") if a.append else None
        if led:
            clauses = led["clauses"] + [c for c in clauses if c not in led["clauses"]]
        led = {"clauses": clauses[:40], "base": (led or {}).get("base") or task.get("base") or head(root),
               "title": task.get("title", "")}
        save("ledger.json", led)
        if not a.append:
            save("claims.json", {})
        for i, c in enumerate(led["clauses"]):
            print(f"R{i + 1}. {c}")
        return 0
    led = load("ledger.json")
    if not led:
        print("no ledger here: `af.py ledger init \"clause\" …` first")
        return 1
    claims = load("claims.json", {}) or {}
    if a.action == "claim":
        m = re.fullmatch(r"R?(\d+)", a.ref.strip(), re.I)
        if not m or not 1 <= int(m.group(1)) <= len(led["clauses"]):
            raise SystemExit(f"no clause {a.ref} (R1..R{len(led['clauses'])})")
        state = a.state.upper()
        if state not in STATES or state == "WRITTEN":
            raise SystemExit("state: OPEN, BUILT, DEFAULTED or DECLARED")
        claims[f"R{m.group(1)}"] = {"state": state, "kind": a.kind, "evidence": a.evidence or [], "note": a.note or "",
                                    "at": time.time()}
        save("claims.json", claims)
        r = evaluate(led, claims, root)["clauses"][int(m.group(1)) - 1]
        print(f"R{r['n']}: {r['state']}" + (f" — ⚠ {'; '.join(r['problems'])}" if r["problems"] else ""))
        return 0
    res = evaluate(led, claims, root)
    md = markdown(res, led.get("title", ""))
    (state_dir() / "LEDGER.md").write_text(md, encoding="utf-8")
    if a.action == "check":
        led["checked_fp"] = res["fp"]
        led["checked_at"] = time.time()
        save("ledger.json", led)
    print(md)
    print(f"(saved to {state_dir() / 'LEDGER.md'})")
    return 0 if res["complete"] else 2


# -- review ----------------------------------------------------------------------------------------------
def cmd_review(a: argparse.Namespace) -> int:
    root = repo_root()
    if dirty(root):
        print("commit the work first: a review is recorded on a commit")
        return 1
    rec = {"verdict": a.verdict, "head": head(root), "fp": fingerprint(root), "summary": a.summary or "",
           "reviewers": a.reviewers or [], "at": time.time()}
    save("review.json", rec)
    print(f"review recorded: {a.verdict} on {rec['head'][:10]}")
    return 0


# -- test environments -------------------------------------------------------------------------------------
def env_id(root: Path) -> str:
    """A stable id for this worktree's environments: label value and name prefix of what they create."""
    return f"{slug(root.name)[:24]}-{hashlib.sha1(str(root.resolve()).encode()).hexdigest()[:6]}"


def engine() -> str:
    for exe in ("docker", "podman"):
        if subprocess.run(["sh", "-c", f"command -v {exe}"], capture_output=True).returncode == 0:
            return exe
    return ""


def labelled(exe: str, kind: str, eid: str) -> list[str]:
    args = {"container": ["ps", "-aq"], "network": ["network", "ls", "-q"], "volume": ["volume", "ls", "-q"]}[kind]
    p = subprocess.run([exe, *args, "--filter", f"label=aifactory.env={eid}"], capture_output=True, text=True)
    return [x for x in p.stdout.split() if x] if p.returncode == 0 else []


def cmd_env(a: argparse.Namespace) -> int:
    root = repo_root()
    eid = env_id(root)
    envs: dict[str, Any] = load("envs.json", {}) or {}
    if a.action == "id":
        print(eid)
        return 0
    if a.action == "label":
        print(f"--label aifactory.env={eid}")
        return 0
    if a.action == "add":
        if not a.name or not a.down:
            raise SystemExit("usage: af.py env add <name> --down '<command that removes it>' [--note …] [--url …]")
        envs[a.name] = {"name": a.name, "down": a.down, "note": a.note, "urls": a.url or [], "at": time.time(),
                        "id": eid}
        save("envs.json", envs)
        print(f"environment «{a.name}» recorded; remove it with `af.py env down {a.name}`")
        return 0
    if a.action == "list":
        exe = engine()
        stray = labelled(exe, "container", eid) if exe else []
        if not envs and not stray:
            print("no test environment recorded here")
            return 0
        for e in envs.values():
            age = int((time.time() - e["at"]) / 60)
            print(f"- {e['name']} (up {age} min){': ' + e['note'] if e.get('note') else ''}"
                  + (f" — {', '.join(e['urls'])}" if e.get("urls") else "") + f"\n  down: {e['down']}")
        if stray:
            print(f"containers labelled aifactory.env={eid}: {len(stray)} ({exe} ps --filter label=aifactory.env={eid})")
        return 0
    # down
    names = list(envs) if a.all else [a.name] if a.name else []
    if not names and not a.all:
        raise SystemExit("usage: af.py env down <name> | --all")
    failed = 0
    for n in names:
        e = envs.get(n)
        if not e:
            print(f"no environment named {n}")
            failed += 1
            continue
        print(f"== down {n}: {e['down']}")
        r = execute(e["down"], root, a.timeout, echo=True)
        if r["code"] == 0:
            envs.pop(n)
        else:
            failed += 1
            print(f"down of {n} FAILED (exit {r['code']}): it stays recorded")
    save("envs.json", envs)
    if a.all:
        exe = engine()
        for kind in ("container", "network", "volume") if exe else ():
            ids = labelled(exe, kind, eid)
            if ids:
                rm = {"container": ["rm", "-f"], "network": ["network", "rm"], "volume": ["volume", "rm", "-f"]}[kind]
                p = subprocess.run([exe, *rm, *ids], capture_output=True, text=True)
                print(f"removed {len(ids)} labelled {kind}(s)" if p.returncode == 0 else f"{kind}s: {p.stderr.strip()}")
    return 1 if failed else 0


# -- misc ------------------------------------------------------------------------------------------------
def cmd_where(_: argparse.Namespace) -> int:
    print(state_dir())
    return 0


def cmd_detect(a: argparse.Namespace) -> int:
    det = detected(repo_root())
    if a.json:
        print(json.dumps(det, ensure_ascii=False, indent=1))
        return 0
    for k, v in (det.get("suggestions") or {}).items():
        print(f"{k}: {v if not isinstance(v, list) else json.dumps(v, ensure_ascii=False)}")
    for e in det.get("evidence") or []:
        print(f"evidence: {e}")
    for n in det.get("notes") or []:
        print(f"note: {n}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="af.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("run", help="run a shell command and record it as evidence cmd:<n>")
    p.add_argument("--label", default="")
    p.add_argument("--timeout", type=int, default=1800)
    p.add_argument("command", nargs=argparse.REMAINDER)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("checks", help="the project's checks (from .claude/aifactory.json, CI, manifests)")
    p.add_argument("action", choices=("list", "run"))
    p.add_argument("--only", nargs="*")
    p.add_argument("--install", action="store_true", help="run the install command first")
    p.add_argument("--quiet", action="store_true", help="print only the output of failing checks")
    p.add_argument("--timeout", type=int, default=1800)
    p.set_defaults(fn=cmd_checks)

    p = sub.add_parser("task", help="the task of this worktree")
    p.add_argument("action", choices=("start", "show", "status", "close"))
    p.add_argument("title", nargs="?", default="")
    p.add_argument("--kind", default="feature", choices=("feature", "issue", "quick", "product"))
    p.add_argument("--branch", default="")
    p.add_argument("--no-branch", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--status", dest="status", default="building")
    p.set_defaults(fn=cmd_task)

    p = sub.add_parser("ledger", help="requirements with proof")
    p.add_argument("action", choices=("init", "claim", "check", "show"))
    p.add_argument("clauses", nargs="*", help="init: the clauses")
    p.add_argument("--file", help="init: one clause per line")
    p.add_argument("--append", action="store_true", help="init: add to the existing clauses")
    p.add_argument("--ref", default="", help="claim: R<n>")
    p.add_argument("--state", default="OPEN", help="claim: BUILT, DEFAULTED, DECLARED, OPEN")
    p.add_argument("--kind", default="behaves", choices=("behaves", "exists"))
    p.add_argument("--evidence", "-e", action="append", help="claim: check:<name>, cmd:<n>, test:<name>, file:<path>")
    p.add_argument("--note", default="")
    p.set_defaults(fn=cmd_ledger)

    p = sub.add_parser("review", help="record the verdict of a review of the current commit")
    p.add_argument("--verdict", required=True, choices=("pass", "changes"))
    p.add_argument("--summary", default="")
    p.add_argument("--reviewers", nargs="*")
    p.set_defaults(fn=cmd_review)

    p = sub.add_parser("env", help="disposable test environments: record, list, remove")
    p.add_argument("action", choices=("id", "label", "add", "list", "down"))
    p.add_argument("name", nargs="?", default="")
    p.add_argument("--down", default="", help="add: the command that removes it")
    p.add_argument("--note", default="", help="add: what it is (no secrets)")
    p.add_argument("--url", action="append", help="add: where it listens")
    p.add_argument("--all", action="store_true", help="down: every recorded environment and labelled leftovers")
    p.add_argument("--timeout", type=int, default=600)
    p.set_defaults(fn=cmd_env)

    p = sub.add_parser("detect", help="stack, check and install commands suggested by CI and manifests")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_detect)

    p = sub.add_parser("where", help="the state directory of this worktree")
    p.set_defaults(fn=cmd_where)

    a = ap.parse_args(argv)
    if a.cmd == "run" and a.command and a.command[0] == "--":
        a.command = a.command[1:]
    if a.cmd == "ledger" and a.action == "claim" and not a.ref and a.clauses:
        a.ref = a.clauses[0]
        if len(a.clauses) > 1 and a.state == "OPEN":
            a.state = a.clauses[1]
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
