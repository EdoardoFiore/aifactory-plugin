"""Quick, local detection of a repository's stack and of the project settings that fit it.

No LLM and no code execution: reads CI workflows and manifest files and suggests sandbox image, install,
test, lint and typecheck commands. CI commands are the strongest signal (they are what the maintainers
actually run); manifests fill the gaps. Every suggestion comes with the evidence it is based on.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

try:  # PyYAML when installed; otherwise a small reader of `run:` lines (see _mini_ci)
    import yaml
except ImportError:  # pragma: no cover - depends on the machine
    yaml = None

SKIP = {".git", "node_modules", ".venv", "venv", "target", "dist", "build", "__pycache__", "vendor"}
TEST_RX = re.compile(r"^(python -m )?(pytest|tox|nox)\b|^(npm|pnpm|yarn)( run)? test\b|^(go|cargo) test\b|"
                     r"^(phpunit|vendor/bin/phpunit|bundle exec rspec|make test)\b|^node --test\b|"
                     r"^(npx |pnpm exec |yarn )?(vitest|jest|mocha)\b|^(bun|deno) test\b")
LINT_RX = re.compile(r"^(ruff( check)?|flake8|pylint|eslint|npx eslint|(npm|pnpm|yarn)( run)? lint|golangci-lint|"
                     r"cargo clippy|cargo fmt --check|black --check)\b")
TYPE_RX = re.compile(r"^(mypy|pyright|tsc|npx tsc|(npm|pnpm|yarn)( run)? (typecheck|type-check)|vue-tsc)\b")
PIP_RX = re.compile(r"^(python -m )?pip install\b")
# a build the CI runs after its checks: it can fail where test, lint and typecheck pass (another tsconfig,
# code generation, a bundler). Deploy, publish and release steps are never taken.
BUILD_RX = re.compile(r"^((npm|pnpm|yarn)( run)? build(:[\w-]+)?|npx (vite|tsc -b|next|nuxt|astro|ng|webpack)( build)?\b|"
                      r"vite build|tsc -b|node [\w./-]*build[\w.-]*\.(m?js|cjs)|cargo build|go build|make( build)?$|"
                      r"python -m build|mvn( -\w+)* (package|verify)|\./gradlew (build|assemble))\b")
NOT_BUILD_RX = re.compile(r"\b(deploy|publish|release|upload|push|docker push|gh release)\b")


def _files(root: Path, depth: int = 3) -> list[Path]:
    out: list[Path] = []

    def walk(d: Path, lvl: int) -> None:
        try:
            entries = sorted(d.iterdir())
        except OSError:
            return
        for e in entries:
            if e.is_dir():
                if e.name not in SKIP and not e.is_symlink() and lvl < depth:
                    walk(e, lvl + 1)
            elif e.is_file():
                out.append(e)
    walk(root, 0)
    ignored = _git_ignored(root, out)
    return [f for f in out if f not in ignored]


def _git_ignored(root: Path, files: list[Path]) -> set[Path]:
    """Files git ignores (build output, runtime data, cloned repositories): not the project's manifests."""
    import subprocess
    if not files:
        return set()
    try:
        rel = "\0".join(str(f.relative_to(root)) for f in files)
        p = subprocess.run(["git", "-C", str(root), "check-ignore", "-z", "--stdin"], input=rel.encode(),
                           capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return set()
    return {root / x for x in p.stdout.decode(errors="replace").split("\0") if x}


# Tools a GitHub-hosted Ubuntu runner has preinstalled that slim Debian images often lack, with the Debian
# package that provides each. Only the ones the repository's own shell scripts check for are installed.
RUNNER_TOOLS = {"jq": "jq", "zip": "zip", "unzip": "unzip", "curl": "curl", "wget": "wget", "rsync": "rsync",
                "xmllint": "libxml2-utils", "sqlite3": "sqlite3", "shellcheck": "shellcheck", "xz": "xz-utils",
                "bc": "bc", "file": "file", "openssl": "openssl", "make": "make", "git": "git", "zstd": "zstd"}
REQUIRES_RX = re.compile(r"\b(?:command -v|which|hash|type -p)\s+[\"']?([a-z0-9][\w.-]*)|\bfor tool in ([\w .-]+);")


def _script_tools(files: list[Path], root: Path) -> tuple[list[str], list[str]]:
    """Runner tools the repository's shell scripts require (`command -v jq`, `for tool in curl jq; do`):
    (debian packages, evidence)."""
    found: dict[str, str] = {}
    for f in files:
        if f.suffix not in (".sh", ".bash", "") or f.stat().st_size > 200_000:
            continue
        text = _read(f, 200_000)
        if f.suffix == "" and not (text.startswith("#!") and "sh" in text.split("\n", 1)[0]):
            continue  # files without extension: only shell scripts (by their shebang)
        for m in REQUIRES_RX.finditer(text):
            for name in (m.group(1) or m.group(2) or "").split():
                if name in RUNNER_TOOLS and name not in found:
                    found[name] = str(f.relative_to(root))
    pkgs = sorted({RUNNER_TOOLS[t] for t in found})
    return pkgs, [f"strumento di sistema {t}: richiesto da {where}" for t, where in sorted(found.items())]


def _read(p: Path, limit: int = 400_000) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:limit] if p.stat().st_size <= limit else ""
    except OSError:
        return ""


def _ci_steps(root: Path) -> list[dict[str, Any]]:
    """Every `run:` line of GitHub Actions / GitLab CI, with the job and its working directory."""
    if yaml is None:
        return _mini_ci(root)
    steps: list[dict[str, Any]] = []
    docs = []
    for wf in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        try:
            doc = yaml.safe_load(_read(wf)) or {}
        except yaml.YAMLError:
            continue
        if isinstance(doc, dict):
            docs.append((0 if _gates_changes(doc) else 1, wf, doc))
    # workflows that check pushes to branches or pull requests first: those are the project's gate; a
    # release workflow run only on tags may check other things (or a wider set of files)
    for _, wf, doc in sorted(docs, key=lambda t: t[0]):
        for jname, job in (doc.get("jobs") or {}).items():
            if not isinstance(job, dict):
                continue
            jdir = ((job.get("defaults") or {}).get("run") or {}).get("working-directory", "")
            versions: dict[str, Any] = {}
            for idx, st in enumerate(job.get("steps") or []):
                if not isinstance(st, dict):
                    continue
                w = st.get("with") or {}
                for k in ("python-version", "node-version", "go-version", "php-version", "java-version",
                          "python-version-file", "node-version-file", "go-version-file"):
                    if w.get(k):
                        versions[k] = str(w[k])
                matrix = ((job.get("strategy") or {}).get("matrix") or {})
                if isinstance(matrix, dict):
                    for inc in matrix.get("include") or []:
                        for k, v in (inc or {}).items():
                            versions.setdefault(f"matrix.{k}", _yaml_str(v))
                    for k, v in matrix.items():
                        if k not in ("include", "exclude") and isinstance(v, list) and v:
                            versions.setdefault(f"matrix.{k}", _yaml_str(v[0]))
                if isinstance(st.get("run"), str):
                    for line in st["run"].splitlines():
                        line = line.strip()
                        if line and not line.startswith("#"):
                            steps.append({"file": f".github/workflows/{wf.name}", "job": jname, "cmd": line,
                                          "dir": st.get("working-directory") or jdir, "versions": dict(versions),
                                          "idx": idx, "script": st["run"], "step_name": st.get("name", "")})
    gl = root / ".gitlab-ci.yml"
    if gl.is_file():
        try:
            doc = yaml.safe_load(_read(gl)) or {}
        except yaml.YAMLError:
            doc = {}
        for jname, job in doc.items():
            if isinstance(job, dict):
                for line in (job.get("script") or []):
                    if isinstance(line, str):
                        steps.append({"file": ".gitlab-ci.yml", "job": jname, "cmd": line.strip(), "dir": "",
                                      "versions": {"image": str(job.get("image", ""))}})
    return steps


def _mini_ci(root: Path) -> list[dict[str, Any]]:
    """`run:` lines of GitHub Actions and `script:` lines of GitLab CI without PyYAML: job names from the
    indentation under `jobs:`, single-line and block (`|`, `>`) values. Less exact than the YAML reader
    (no matrix, no versions), enough to find the commands the maintainers run."""
    steps: list[dict[str, Any]] = []
    files = [(f".github/workflows/{wf.name}", wf) for wf in sorted((root / ".github" / "workflows").glob("*.y*ml"))]
    for name, wf in files:
        lines = _read(wf).splitlines()
        job, jind, in_jobs, block, bind, idx, wdir = "", -1, False, False, 0, 0, ""
        for raw in lines:
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            ind = len(raw) - len(raw.lstrip())
            text = raw.strip()
            if block:
                if ind > bind:
                    steps.append({"file": name, "job": job, "cmd": text, "dir": wdir, "versions": {}, "idx": idx,
                                  "script": "", "step_name": ""})
                    continue
                block = False
            if ind == 0:
                in_jobs = text.startswith("jobs:")
                continue
            if in_jobs and (jind < 0 or ind <= jind) and text.endswith(":") and not text.startswith("-"):
                job, jind = text[:-1].strip("'\""), ind
                continue
            if text.startswith("- "):
                idx += 1
                wdir = ""
                text = text[2:].strip()
            m = re.match(r"working-directory:\s*(\S+)", text)
            if m:
                wdir = m.group(1).strip("'\"")
                continue
            m = re.match(r"run:\s*(.*)$", text)
            if m and job:
                val = m.group(1).strip()
                if val in ("|", ">", "|-", ">-", "|+", ">+"):
                    block, bind = True, ind
                elif val:
                    steps.append({"file": name, "job": job, "cmd": val.strip("'\""), "dir": wdir, "versions": {},
                                  "idx": idx, "script": val, "step_name": ""})
    gl = root / ".gitlab-ci.yml"
    if gl.is_file():
        job, in_script, sind = "", False, 0
        for raw in _read(gl).splitlines():
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            ind = len(raw) - len(raw.lstrip())
            text = raw.strip()
            if ind == 0 and text.endswith(":"):
                job, in_script = text[:-1], False
                continue
            if text.startswith("script:"):
                in_script, sind = True, ind
                continue
            if in_script and ind >= sind and text.startswith("- "):
                steps.append({"file": ".gitlab-ci.yml", "job": job, "cmd": text[2:].strip().strip("'\""), "dir": "",
                              "versions": {}})
            elif in_script and ind <= sind:
                in_script = False
    return steps


def _gates_changes(doc: dict[str, Any]) -> bool:
    """Whether a GitHub workflow runs on pull requests or on pushes to branches (not only on tags)."""
    on = doc.get("on", doc.get(True))  # YAML 1.1 reads a bare `on:` key as True
    if isinstance(on, str):
        on = [on]
    if isinstance(on, list):
        return "pull_request" in on or "push" in on
    if not isinstance(on, dict):
        return False
    if "pull_request" in on or "pull_request_target" in on:
        return True
    push = on.get("push", False)
    if push is None:
        return True  # `push:` with no filter: every push
    if isinstance(push, dict):
        return bool(push.get("branches") or push.get("branches-ignore")) or not push.get("tags")
    return False


def _yaml_str(v: Any) -> str:
    return str(v).lower() if isinstance(v, bool) else str(v)


CHECK_RXS = [TEST_RX, LINT_RX, TYPE_RX, re.compile(r"^python -m (compileall|py_compile)\b|^bash -n\b|^for .*bash -n")]
DIAG_RX = re.compile(r"^(pip (freeze|list)|cat |ls\b|echo |env$|printenv|which |\w+ --version$)")
SETUP_RX = re.compile(r"^(sudo )?(apt-get|apt|apk|dnf|yum) |^rustup |^cargo install |^go install |^npm (i|install) -g ")
EXPR_RX = re.compile(r"\$\{\{\s*(.*?)\s*\}\}")


def _ci_install(steps: list[dict[str, Any]], at: dict[str, Any], only_setup: bool = False) -> tuple[str, list[str]]:
    """The shell the CI job runs before its check step: the project's own way of installing dependencies.

    Matrix values are filled in with their first value; a script that needs any other CI expression
    (secrets, contexts) is left out and reported. `only_setup` keeps system tooling lines only.
    """
    if "idx" not in at:
        return "", []
    seen: dict[int, dict[str, Any]] = {}
    for s in steps:
        if s["file"] == at["file"] and s["job"] == at["job"] and s.get("idx", 1 << 30) < at["idx"]:
            seen.setdefault(s["idx"], s)
    out: list[str] = []
    skipped: list[str] = []
    for idx in sorted(seen):
        s = seen[idx]
        lines = [ln.strip() for ln in s["script"].splitlines()]
        code = [ln for ln in lines if ln and not ln.startswith("#")]
        if code and all(any(rx.search(ln) for rx in CHECK_RXS) for ln in code):
            continue  # another check (lint, compile) rather than setup
        script = s["script"]

        def sub(m: re.Match) -> str:
            mm = re.fullmatch(r"matrix\.(\w+)", m.group(1))
            if mm and f"matrix.{mm.group(1)}" in s["versions"]:
                return s["versions"][f"matrix.{mm.group(1)}"]
            raise KeyError(m.group(1))
        try:
            script = EXPR_RX.sub(sub, script)
        except KeyError as e:
            skipped.append(f"«{s['step_name'] or code[0][:60]}» usa ${{{{ {e.args[0]} }}}}")
            continue
        body = []
        for ln in script.splitlines():
            st = ln.strip()
            if only_setup and st and not st.startswith("#") and not SETUP_RX.search(st):
                continue
            if DIAG_RX.search(st):
                continue
            body.append(re.sub(r"^(\s*)sudo ", r"\1", ln))
        text = "\n".join(body).strip()
        if text:
            out.append(_in(s["dir"], f"( {text}\n)") if s["dir"] else text)
    return "\n".join(out), skipped


def _in(dir_: str, cmd: str) -> str:
    return f"cd {dir_} && {cmd}" if dir_ and dir_ not in (".", "./") else cmd


def _resolve(expr: str, versions: dict[str, Any]) -> str:
    m = re.match(r"\$\{\{\s*matrix\.(\w+)\s*\}\}", expr)
    return versions.get(f"matrix.{m.group(1)}", "") if m else expr


NODE_LTS = {"argon": "4", "boron": "6", "carbon": "8", "dubnium": "10", "erbium": "12", "fermium": "14",
            "gallium": "16", "hydrogen": "18", "iron": "20", "jod": "22", "krypton": "24"}


TOOL_NAMES = {"Python": ("python",), "JavaScript/TypeScript": ("node", "nodejs"), "Go": ("go", "golang")}
VERSION_RX = {"Python": r"(3\.\d+)", "JavaScript/TypeScript": r"v?(\d+)", "Go": r"(1\.\d+)"}


def _first_version(value: Any, lang: str) -> str:
    """A major (Node) or major.minor version from a tool entry: "3.12", ["20", "18"], {version = "1.22"}."""
    if isinstance(value, list):
        value = value[0] if value else ""
    if isinstance(value, dict):
        value = value.get("version", "")
    m = re.match(VERSION_RX[lang], str(value).strip().removeprefix("lts/"))
    return m.group(1) if m else ""


def _mise_version(rel: dict[str, Path], lang: str) -> tuple[str, str]:
    """The version a mise configuration pins ([tools] of mise.toml, .mise.toml, .config/mise.toml)."""
    import tomllib
    for name in ("mise.toml", ".mise.toml", ".config/mise.toml", "mise/config.toml"):
        f = rel.get(name)
        if not f or lang not in TOOL_NAMES:
            continue
        try:
            tools = (tomllib.loads(_read(f)) or {}).get("tools") or {}
        except (tomllib.TOMLDecodeError, ValueError):
            continue
        for t in TOOL_NAMES[lang]:
            v = _first_version(tools.get(t), lang) if t in tools else ""
            if v:
                return v, name
    return "", ""


def _jsonc(text: str) -> Any:
    """JSON with comments and trailing commas (devcontainer.json), without touching strings such as URLs."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        else:
            out.append(c)
        i += 1
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", "".join(out)))


def _devcontainer_version(rel: dict[str, Path], lang: str) -> tuple[str, str]:
    """The version a dev container pins: a feature's `version` option, or the tag of a stack image
    (e.g. mcr.microsoft.com/devcontainers/python:1-3.12-bookworm, node:20)."""
    for name in (".devcontainer/devcontainer.json", ".devcontainer.json"):
        f = rel.get(name)
        if not f or lang not in TOOL_NAMES:
            continue
        try:
            dc = _jsonc(_read(f)) or {}
        except ValueError:
            continue
        for feat, opts in (dc.get("features") or {}).items():
            base = feat.rsplit("/", 1)[-1].split(":")[0]
            if base in TOOL_NAMES[lang] and isinstance(opts, dict):
                v = _first_version(opts.get("version"), lang)
                if v:
                    return v, name
        img = str(dc.get("image") or "")
        repo, _, tag = img.rpartition(":")
        if repo and repo.rsplit("/", 1)[-1] in TOOL_NAMES[lang]:
            m = re.search(r"(?:^|-)" + VERSION_RX[lang].replace("v?", ""), tag)
            if m:
                return m.group(1), name
    return "", ""


def _version_file(rel: dict[str, Path], lang: str, vers: dict[str, Any]) -> tuple[str, str]:
    """The runtime version the repository pins in its own files: (version, file), or ("", "").

    Read when the CI gives no explicit version: `*-version-file` inputs of setup actions, then the
    usual files (.nvmrc, .node-version, .python-version, .tool-versions, mise.toml, devcontainer.json,
    package.json engines/volta)."""
    def read(name: str) -> str:
        f = rel.get(name)
        return _read(f).strip() if f else ""
    key = {"Python": "python-version-file", "JavaScript/TypeScript": "node-version-file", "Go": "go-version-file"}.get(lang)
    files = ([str(vers[key]).strip().lstrip("./")] if key and vers.get(key) else []) + {
        "Python": [".python-version"], "JavaScript/TypeScript": [".nvmrc", ".node-version"], "Go": []}.get(lang, [])
    for name in files:
        txt = read(name).splitlines()[0].strip() if read(name) else ""
        if name.endswith("package.json") or name.endswith("go.mod"):
            continue
        if lang == "JavaScript/TypeScript":
            t = txt.lower().removeprefix("v")
            if t.startswith("lts/"):
                t = NODE_LTS.get(t[4:], "22")
            m = re.match(r"(\d+)", t)
            if m:
                return m.group(1), name
        elif lang == "Python":
            m = re.match(r"(3\.\d+)", txt)
            if m:
                return m.group(1), name
    tool = {"Python": "python", "JavaScript/TypeScript": "nodejs", "Go": "golang"}.get(lang)
    m = re.search(rf"^{tool}\s+v?(\d+(?:\.\d+)?)", read(".tool-versions"), re.M) if tool else None
    if m:
        return m.group(1), ".tool-versions"
    v, src = _mise_version(rel, lang)
    if v:
        return v, src
    v, src = _devcontainer_version(rel, lang)
    if v:
        return v, src
    if lang == "JavaScript/TypeScript" and rel.get("package.json"):
        try:
            pkg = json.loads(read("package.json")) or {}
        except ValueError:
            pkg = {}
        volta = str((pkg.get("volta") or {}).get("node") or "")
        eng = str((pkg.get("engines") or {}).get("node") or "")
        m = re.match(r"v?(\d+)", volta) or re.search(r"(?:>=|\^|~|=)?\s*v?(\d+)", eng)
        if m:
            return m.group(1), "package.json (volta)" if volta else "package.json (engines)"
    return "", ""


def _py_tests(rel: dict[str, Path]) -> bool:
    return any(Path(r).parts[0] in ("tests", "test") or re.match(r"test_\w+\.py$|\w+_test\.py$", Path(r).name)
               for r in rel)


def detect(path: str | Path) -> dict[str, Any]:
    root = Path(path)
    files = _files(root)
    rel = {str(f.relative_to(root)): f for f in files}
    names = {f.name for f in files}
    steps = _ci_steps(root)
    evidence: list[str] = []
    notes: list[str] = []
    comps: list[dict[str, Any]] = []

    # -- components by manifest ----------------------------------------------------
    py = [r for r in rel if Path(r).name in ("pyproject.toml", "setup.py", "setup.cfg") or
          re.match(r"requirements[\w.-]*\.txt$", Path(r).name)]
    node = [r for r in rel if Path(r).name == "package.json"]
    rust = [r for r in rel if Path(r).name == "Cargo.toml"]
    go = [r for r in rel if Path(r).name == "go.mod"]
    php = [r for r in rel if Path(r).name == "composer.json"]
    if py:
        comps.append({"language": "Python", "where": sorted({str(Path(r).parent) for r in py})})
    if node:
        comps.append({"language": "JavaScript/TypeScript", "where": sorted({str(Path(r).parent) for r in node})})
    if rust:
        comps.append({"language": "Rust", "where": sorted({str(Path(r).parent) for r in rust})[:5]})
    if go:
        comps.append({"language": "Go", "where": sorted({str(Path(r).parent) for r in go})})
    if php:
        comps.append({"language": "PHP", "where": sorted({str(Path(r).parent) for r in php})})
    if not comps and any(n.endswith(".html") for n in names):
        comps.append({"language": "HTML/JS statico", "where": ["."]})

    # -- commands from CI --------------------------------------------------------------
    def first(rx: re.Pattern) -> dict[str, Any] | None:
        return next((s for s in steps if rx.search(s["cmd"])), None)

    s_test, s_lint, s_type = first(TEST_RX), first(LINT_RX), first(TYPE_RX)
    builds = [st for st in steps if BUILD_RX.search(st["cmd"]) and not NOT_BUILD_RX.search(st["cmd"])]
    # the build of the job that runs the tests, else the first one
    s_build = next((b for b in builds if s_test and b["file"] == s_test["file"] and b["job"] == s_test["job"]),
                   builds[0] if builds else None)
    sug: dict[str, str] = {}
    main = None  # the component the suggested image serves
    if s_test:
        sug["test_command"] = _in(s_test["dir"], s_test["cmd"])
        evidence.append(f"test: «{s_test['cmd']}» in {s_test['file']} (job {s_test['job']})")
        main = s_test
    if s_lint:
        sug["lint_command"] = _in(s_lint["dir"], s_lint["cmd"])
        evidence.append(f"lint: «{s_lint['cmd']}» in {s_lint['file']} (job {s_lint['job']})")
    if s_type:
        sug["typecheck_command"] = _in(s_type["dir"], s_type["cmd"])
        evidence.append(f"typecheck: «{s_type['cmd']}» in {s_type['file']} (job {s_type['job']})")
    if s_build:
        sug["build_command"] = _in(s_build["dir"], s_build["cmd"])
        evidence.append(f"build: «{s_build['cmd']}» in {s_build['file']} (job {s_build['job']})")

    lang = None
    if main:
        c = main["cmd"]
        lang = ("Python" if re.match(r"(python -m )?(pytest|tox|nox)", c) else
                "Rust" if c.startswith("cargo") else "Go" if c.startswith("go ") else
                "PHP" if "phpunit" in c else "JavaScript/TypeScript" if re.match(r"(npm|pnpm|yarn)", c) else None)
    if not lang and comps:
        lang = comps[0]["language"]

    # -- image -------------------------------------------------------------------------
    vers = (main or {}).get("versions") or next((s["versions"] for s in steps if s["versions"]), {})
    if lang == "Python":
        v = _resolve(str(vers.get("python-version", "")), vers)
        if not v:
            v, src = _version_file(rel, lang, vers)
            if v:
                evidence.append(f"versione Python da {src}")
        if not v:
            pp = rel.get("pyproject.toml")
            m = re.search(r'requires-python\s*=\s*"[^"\d]*(3\.\d+)', _read(pp)) if pp else None
            v = m.group(1) if m else "3.12"
        sug["sandbox_image"] = f"python:{v}-slim"
        evidence.append(f"immagine: Python {v} ({'CI' if vers.get('python-version') else 'pyproject o predefinito'})")
    elif lang == "JavaScript/TypeScript":
        v = _resolve(str(vers.get("node-version", "")), vers)
        if not v:
            v, src = _version_file(rel, lang, vers)
            if v:
                evidence.append(f"versione Node da {src}")
        v = v or "22"
        sug["sandbox_image"] = f"node:{v.split('.')[0]}-bookworm"
        evidence.append(f"immagine: Node {v}")
    elif lang == "Rust":
        tc = rel.get("rust-toolchain.toml") or rel.get("rust-toolchain")
        m = re.search(r'(?:channel\s*=\s*"|^)(1\.\d+(?:\.\d+)?)', _read(tc), re.M) if tc else None
        sug["sandbox_image"] = f"rust:{m.group(1) if m else '1'}-bookworm"
        if m:
            evidence.append(f"versione Rust da {tc.name}")
    elif lang == "Go":
        v = _resolve(str(vers.get("go-version", "")), vers)
        if not v and go:
            m = re.search(r"^go (\d+\.\d+)", _read(rel[go[0]]), re.M)
            v = m.group(1) if m else ""
        sug["sandbox_image"] = f"golang:{v or '1'}-bookworm"
    elif lang == "PHP":
        sug["sandbox_image"] = "php:8.3-cli"

    # -- install -------------------------------------------------------------------------
    if lang == "Python":
        pips = [s for s in steps if PIP_RX.search(s["cmd"]) and "--upgrade pip" not in s["cmd"]
                and (not main or s["job"] == main["job"])]
        reqs = sorted(r for r in rel if re.match(r"requirements(-dev|-test|_dev|_test)?\.txt$", Path(r).name))
        locks = {str(Path(r).parent): r for r in rel if Path(r).name == "requirements.lock"}
        parts: list[str] = []
        usable = pips
        ci, skipped = _ci_install(steps, main) if main else ("", [])
        for sk in skipped:
            notes.append(f"install della CI: passo saltato perché {sk}; completa a mano se serve")
        if reqs and not ci:
            for r in reqs[:3]:
                lock = locks.get(str(Path(r).parent))
                parts.append(f"pip install -q -r {r}" + (f" -c {lock}" if lock and Path(r).name == "requirements.txt" else ""))
            evidence.append("dipendenze: " + ", ".join(reqs[:3]))
        elif "pyproject.toml" in rel and not ci:
            parts.append("pip install -q -e '.[dev,test]' || pip install -q -e .")
            evidence.append("dipendenze: pyproject.toml")
        if ci:
            parts.append(ci)
            evidence.append(f"install: gli script della CI prima dei test (job {main['job']}, {main['file']})")
        extra = []
        for s in ([] if ci else usable):
            if "-r " not in s["cmd"] and " -e " not in s["cmd"]:
                extra += [a for a in s["cmd"].split()[2:] if not a.startswith("-")]
        # tools the suggested checks call but the install does not mention (e.g. a linter from another job)
        used = " ".join(v for k, v in sug.items() if k.endswith("_command"))
        tools = [t for t in ("pytest", "ruff", "mypy", "flake8", "pylint", "pyright") if re.search(rf"\b{t}\b", used)
                 and not re.search(rf"\b{t}\b", "\n".join(parts))]
        if "test_command" not in sug and _py_tests(rel):  # no CI: pytest also runs unittest-style tests
            sug["test_command"] = "python -m pytest -q"
            evidence.append("test: cartella o file di test Python (pytest)")
            used += " pytest"
            if not re.search(r"\bpytest\b", "\n".join(parts)):
                tools.append("pytest")
        pkgs = list(dict.fromkeys(extra + tools))
        if pkgs:
            parts.append("pip install -q " + " ".join(pkgs))
        if parts:
            sug["install_command"] = "\n".join(parts) if ci else " && ".join(parts)
    elif lang == "JavaScript/TypeScript":
        lock = "pnpm-lock.yaml" if "pnpm-lock.yaml" in names else "yarn.lock" if "yarn.lock" in names else "package-lock.json"
        pm = "pnpm install --frozen-lockfile" if lock == "pnpm-lock.yaml" else (
            "yarn install --frozen-lockfile" if lock == "yarn.lock" else
            "npm ci --no-audit --no-fund" if "package-lock.json" in names else "npm install --no-audit --no-fund")
        sug.setdefault("install_command", pm)  # once, with network, into the prepared image (/node_modules)
        pkg = rel.get("package.json")
        try:
            scripts = (json.loads(_read(pkg)) or {}).get("scripts") or {} if pkg else {}
        except ValueError:
            scripts = {}
        if "test_command" not in sug and isinstance(scripts, dict) and scripts.get("test") and \
                "no test specified" not in str(scripts["test"]):
            sug["test_command"] = "npm test"
            evidence.append("test: script «test» di package.json")
        for key, names_ in (("lint_command", ("lint",)), ("typecheck_command", ("typecheck", "type-check")),
                            ("build_command", ("build",))):
            hit = next((n for n in names_ if isinstance(scripts, dict) and scripts.get(n)), None)
            if key not in sug and hit:
                sug[key] = f"npm run {hit}"
                evidence.append(f"{key.split('_')[0]}: script «{hit}» di package.json")
        evidence.append(f"lockfile: {lock}")
    elif lang == "Go":
        mods = sorted(str(Path(r).parent) for r in go)
        if "install_command" not in sug:  # modules into the image's cache, with network; tests then run offline
            sug["install_command"] = " && ".join(_in("" if d == "." else d, "go mod download") for d in mods[:3])
        if "test_command" not in sug:
            sug["test_command"] = _in("" if mods[0] == "." else mods[0], "go test ./...")
            evidence.append("test: go test sui moduli di go.mod")
    elif lang == "Rust":
        notes.append("Rust: cargo scarica le dipendenze; per test senza rete usa il comando install «cargo fetch»")
        sug.setdefault("test_command", "cargo test --locked --offline")
        sug["install_command"] = "cargo fetch --locked" if not rust else f"cd {Path(rust[0]).parent} && cargo fetch --locked"

    # -- system tools the scripts need (a CI runner has them, a slim image may not) -------------
    pkgs, ev = _script_tools(files, root)
    if pkgs and sug.get("sandbox_image"):
        apt = ("if command -v apt-get >/dev/null; then apt-get update -qq && apt-get install -y -qq "
               f"--no-install-recommends {' '.join(pkgs)} >/dev/null; fi")
        sug["install_command"] = apt + ("\n" + sug["install_command"] if "\n" in sug.get("install_command", "") else
                                        (" && " + sug["install_command"] if sug.get("install_command") else ""))
        evidence += ev

    # -- other stacks: one component each, with its own image ------------------------------
    components: list[dict[str, str]] = []
    for c in comps:
        if c["language"] == lang:
            continue
        comp = _component(c, steps, root, rel)
        if comp:
            components.append(comp)
            evidence.append(f"componente {comp['name']} ({c['language']}): {comp.pop('_from')}")
            if comp.get("network") == "bridge":
                notes.append(f"componente {comp['name']}: le dipendenze si installano nella cartella del progetto, "
                             "quindi i suoi comandi girano con rete (bridge)")
        else:
            notes.append(f"anche {c['language']} in {', '.join(c['where'][:3])}: nessun comando trovato nella CI, "
                         "aggiungi un componente a mano se vuoi che venga controllato")
    if components:
        sug_components = components
    else:
        sug_components = []
    integ = [s["cmd"] for s in steps if re.search(r"playwright|e2e|selenium|cypress", s["cmd"], re.I)]
    if integ or (root / "tests" / "e2e").is_dir():
        notes.append("test e2e/di sistema presenti: richiedono il sistema in esecuzione, non vanno nel comando di test")
    if not steps:
        notes.append("nessuna CI trovata: comandi dedotti dai manifest, verificali")

    if sug_components:
        sug["components"] = sug_components  # type: ignore[assignment]
    return {"components": comps, "language": lang, "suggestions": sug, "evidence": evidence, "notes": notes,
            "ci_files": sorted({s["file"] for s in steps})}


LANG_OF = [("Rust", re.compile(r"^cargo\b")), ("Go", re.compile(r"^go (test|vet|build)\b|^golangci-lint")),
           ("JavaScript/TypeScript", re.compile(r"^(npm|pnpm|yarn|npx|node)\b")),
           ("PHP", re.compile(r"^(composer|phpunit|vendor/bin/)")),
           ("Python", re.compile(r"^(python|pytest|pip|ruff|mypy|tox)\b"))]
SLUG = {"Rust": "rust", "Go": "go", "JavaScript/TypeScript": "web", "PHP": "php", "Python": "python"}


def _offline_cargo(cmd: str) -> str:
    m = re.match(r"^cargo (test|clippy|build|check|run|doc)\b(.*)$", cmd)
    if m and "--offline" not in cmd:
        return f"cargo {m.group(1)} --offline{m.group(2)}"
    return cmd


def _component(c: dict[str, Any], steps: list[dict[str, Any]], root: Path, rel: dict[str, Path]) -> dict[str, str] | None:
    """A sandbox for a second stack, from the CI job that checks it."""
    lang = c["language"]
    rx = dict(LANG_OF).get(lang)
    if not rx:
        return None
    mine = [s for s in steps if rx.search(s["cmd"])]
    if not mine:
        return None
    job = max({s["job"] for s in mine}, key=lambda j: sum(1 for s in mine if s["job"] == j))
    js = [s for s in mine if s["job"] == job]
    d = (js[0]["dir"] or "").strip("./") or (c["where"][0] if c["where"] and c["where"][0] != "." else "")
    pick = lambda r: [s["cmd"] for s in js if r.search(s["cmd"])]
    test, lint, typ = pick(TEST_RX), pick(LINT_RX), pick(TYPE_RX)
    build = [x for x in pick(BUILD_RX) if not NOT_BUILD_RX.search(x)][:1]
    vers = js[0]["versions"]
    comp: dict[str, str] = {"name": SLUG[lang], "dir": d, "network": ""}
    first_check = next((s for s in js if any(rx.search(s["cmd"]) for rx in CHECK_RXS)), js[0])
    ci_setup, _ = _ci_install(steps, first_check, only_setup=True)
    ci_full, _ = _ci_install(steps, first_check)
    if lang == "Rust":
        lock = (root / d / "Cargo.lock").is_file()
        comp["image"] = "rust:1-bookworm"
        comp["install_command"] = ((ci_setup + "\n") if ci_setup else "") + (
            "(rustup toolchain install || rustup show) && cargo fetch" + (" --locked" if lock else "")
            + " && chmod -R a+rwX /usr/local/cargo /usr/local/rustup")
        test, lint, typ = [_offline_cargo(x) for x in test], [_offline_cargo(x) for x in lint], [_offline_cargo(x) for x in typ]
    elif lang == "Go":
        v = _resolve(str(vers.get("go-version", "")), vers)
        comp["image"] = f"golang:{v or '1'}-bookworm"
        comp["install_command"] = ((ci_setup + "\n") if ci_setup else "") + "go mod download && chmod -R a+rwX /go"
    elif lang == "Python":
        v = _resolve(str(vers.get("python-version", "")), vers) or "3.12"
        comp["image"] = f"python:{v}-slim"
        req = "requirements.txt" if (root / d / "requirements.txt").is_file() else ""
        comp["install_command"] = ci_full or (f"pip install -q -r {req}" if req else "pip install -q -e .") + \
            (" && pip install -q " + " ".join(t for t in ("pytest", "ruff", "mypy") if any(t in x for x in test + lint + typ))
             if any(t in x for t in ("pytest", "ruff", "mypy") for x in test + lint + typ) else "")
    elif lang == "JavaScript/TypeScript":
        v = _resolve(str(vers.get("node-version", "")), vers) or "22"
        comp["image"] = f"node:{v.split('.')[0]}-bookworm"
        # once into the prepared image (/node_modules, found from the component's folder): commands stay offline
        comp["install_command"] = ("npm ci --no-audit --no-fund" if (root / d / "package-lock.json").is_file()
                                   else "npm install --no-audit --no-fund")
        test = test[:1]
    elif lang == "PHP":
        comp["image"] = "composer:2"
        comp["install_command"] = ""
        # vendor/ must sit in the project folder (its autoloader resolves paths from there), so composer installs
        # at the start of the command: through the egress proxy, to the registries only
        comp["network"] = "registries"
        test = [f"composer install -q && {x}" for x in test[:1]]
    comp["test_command"] = " && ".join(dict.fromkeys(test))
    comp["lint_command"] = " && ".join(dict.fromkeys(lint))
    comp["typecheck_command"] = " && ".join(dict.fromkeys(typ))
    comp["build_command"] = " && ".join(build)
    if not (comp["test_command"] or comp["lint_command"] or comp["typecheck_command"]):
        return None
    comp["_from"] = f"job {job} di {js[0]['file']}"
    return comp
