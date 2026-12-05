#!/usr/bin/env python3
"""Install versioned ESES documents; never install Agent skills."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
AGENTS = {"codex": "AGENTS.md", "claude": "CLAUDE.md", "gemini": "GEMINI.md"}
START = b"<!-- ESES:BEGIN -->"
END = b"<!-- ESES:END -->"
BLOCK = START + b"\n" + """遵循项目根目录 .eses/ 中固定版本的企业工程规范。
开发前读取 .eses/CONSTITUTION.md、.eses/index.json，按任务影响加载相关 standards、profiles；guides 按需参考。
不可读取须报告；不得扩大任务范围。交付提供适用规则 ID、验证证据和未验证风险。
""".encode() + END + b"\n"
MANIFEST = ".eses/manifest.json"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])

def source():
    if git("status", "--porcelain", "--untracked-files=normal").strip():
        raise ValueError("ESES checkout must be clean")
    sha = git("rev-parse", "HEAD").decode().strip()
    paths = git("ls-tree", "-r", "--name-only", "-z", sha).decode().split("\0")
    selected = [p for p in paths if p in {"CONSTITUTION.md", "index.json", "CHANGELOG.md"}
                or (p.startswith(("standards/", "profiles/", "guides/", "integration/"))
                    and p.endswith(".md"))]
    docs = {".eses/" + p: git("show", sha + ":" + p) for p in selected}
    version = json.loads(docs[".eses/index.json"])["version"]
    if len(docs) != {"1.1.0": 19, "1.2.0": 20}.get(version) or "skills/" in " ".join(selected):
        raise ValueError("unexpected source document set")
    return sha, version, docs

def safe(root, name):
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("unsafe path: " + name)
    p = root
    for part in rel.parts:
        p = p / part
        if p.is_symlink():
            raise ValueError("symlink conflict: " + str(p))
    return p

def read(root, name):
    p = safe(root, name)
    return p.read_bytes() if p.exists() else None

def manifest(root):
    raw = read(root, MANIFEST)
    if raw is None:
        if safe(root, ".eses").exists():
            raise ValueError("unmanaged .eses directory; migrate manually")
        return None
    m = json.loads(raw)
    if m["format"] != 1 or not m["agents"] or not set(m["agents"]) <= set(AGENTS):
        raise ValueError("invalid manifest")
    if set(m["entries"]) != {AGENTS[a] for a in m["agents"]}:
        raise ValueError("invalid entry set")
    for name in m["files"]:
        if not name.startswith(".eses/") or name == MANIFEST:
            raise ValueError("invalid managed path")
        safe(root, name)
    return m

def verify(root, m):
    if not m:
        raise ValueError("ESES not installed")
    actual = set()
    for p in safe(root, ".eses").rglob("*"):
        if p.is_symlink():
            raise ValueError("symlink in .eses")
        if p.is_file():
            actual.add(p.relative_to(root).as_posix())
    if actual != set(m["files"]) | {MANIFEST}:
        raise ValueError("unexpected or missing managed files")
    for name, expected in m["files"].items():
        if digest(read(root, name)) != expected:
            raise ValueError("modified managed file: " + name)
    for name in m["entries"]:
        data = read(root, name) or b""
        if data.count(START) != 1 or data.count(END) != 1 or data.count(BLOCK) != 1:
            raise ValueError("modified instruction block: " + name)

def plan(root, action, agents):
    old = manifest(root)
    if old:
        verify(root, old)
    if action == "uninstall":
        if not old:
            raise ValueError("not installed")
        changes = {p: None for p in old["files"]}
        for name, created in old["entries"].items():
            data = read(root, name).replace(BLOCK, b"", 1)
            changes[name] = None if created and not data else data
        changes[MANIFEST] = None
        return changes
    sha, version, docs = source()
    if old:
        if agents and set(agents) != set(old["agents"]):
            raise ValueError("agent set change requires uninstall then init")
        if action == "init" and old["commit"] != sha:
            raise ValueError("use explicit update")
        agents = old["agents"]
    elif action == "update":
        raise ValueError("install first")
    agents = agents or list(AGENTS)
    changes = dict(docs)
    entries = {}
    if old:
        changes.update({p: None for p in old["files"] if p not in docs})
        entries = old["entries"]
    else:
        for agent in agents:
            name = AGENTS[agent]
            data = read(root, name)
            if data and (START in data or END in data):
                raise ValueError("existing ESES marker: " + name)
            if data and not data.endswith(b"\n"):
                raise ValueError("instruction file needs trailing newline: " + name)
            entries[name] = data is None
            changes[name] = (data or b"") + BLOCK
    m = {"format": 1, "version": version, "commit": sha, "agents": agents,
         "entries": entries, "files": {p: digest(b) for p, b in docs.items()}}
    changes[MANIFEST] = (json.dumps(m, indent=2, sort_keys=True) + "\n").encode()
    return {p: b for p, b in changes.items() if read(root, p) != b}

def write(root, name, data):
    p = safe(root, name)
    if data is None:
        p.unlink()
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=p.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if p.exists():
            os.chmod(temp, p.stat().st_mode & 0o777)
        os.replace(temp, p)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def apply(root, changes):
    before = {p: read(root, p) for p in changes}
    done = []
    try:
        for p, data in changes.items():
            if read(root, p) != before[p]:
                raise ValueError("concurrent change: " + p)
            write(root, p, data)
            done.append(p)
    except Exception:
        for p in reversed(done):
            write(root, p, before[p])
        raise
    folder = safe(root, ".eses")
    if folder.exists():
        for p in sorted(folder.rglob("*"), key=lambda x: len(x.parts), reverse=True):
            if p.is_dir() and not any(p.iterdir()):
                p.rmdir()
        if not any(folder.iterdir()):
            folder.rmdir()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "status", "check", "diff", "update", "uninstall"])
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--agents")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    root = args.project.resolve(strict=True)
    if not root.is_dir() or root == ROOT:
        parser.error("choose an existing business project directory")
    agents = args.agents.split(",") if args.agents else None
    if agents and (len(agents) != len(set(agents)) or not set(agents) <= set(AGENTS)):
        parser.error("agents: codex,claude,gemini")
    try:
        if args.action in ("status", "check"):
            m = manifest(root)
            verify(root, m)
            print(json.dumps({k: m[k] for k in ("version", "commit", "agents")}, ensure_ascii=False))
            print("PASS: document integrity and managed instruction blocks only")
            return
        changes = plan(root, "update" if args.action == "diff" else args.action, agents)
        for name, data in changes.items():
            print(("DELETE" if data is None else "WRITE"), name)
        if not changes:
            print("No changes")
        if not args.dry_run and args.action != "diff":
            apply(root, changes)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, "ESES: " + str(exc) + "\n")

if __name__ == "__main__":
    main()
