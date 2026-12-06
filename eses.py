#!/usr/bin/env python3
"""Install versioned ESES documents; never install Agent skills."""
import argparse
from contextlib import contextmanager
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None

ROOT = Path(__file__).resolve().parent
AGENTS = {"codex": "AGENTS.md", "claude": "CLAUDE.md", "gemini": "GEMINI.md"}
START = b"<!-- ESES:BEGIN -->"
END = b"<!-- ESES:END -->"
MANIFEST = ".eses/manifest.json"
TOP_DOCS = {"CONSTITUTION.md", "index.json", "CHANGELOG.md"}
DOC_DIRS = ("standards/", "modules/", "profiles/", "guides/", "integration/")
REQUIRED_DOCS = {
    ".eses/CONSTITUTION.md",
    ".eses/index.json",
    ".eses/CHANGELOG.md",
    ".eses/integration/AGENTS.md",
    ".eses/integration/acceptance-template.md",
}

LEGACY_BLOCK_V1_1 = (
    START
    + b"\n"
    + """遵循项目根目录 .eses/ 中固定版本的企业工程规范。
开发前读取 .eses/CONSTITUTION.md、.eses/index.json，按任务影响加载相关 standards、profiles；guides 按需参考。
不可读取须报告；不得扩大任务范围。交付提供适用规则 ID、验证证据和未验证风险。
""".encode("utf-8")
    + END
    + b"\n"
)


class ChangePlan(dict):
    """Planned file changes paired with the exact pre-change disk snapshot."""

    def __init__(self, changes, before, expect_no_eses_dir=False):
        super().__init__(changes)
        self.before = dict(before)
        self.expect_no_eses_dir = expect_no_eses_dir


def digest(data):
    return hashlib.sha256(data).hexdigest()


LEGACY_BLOCK_SHAS = {digest(LEGACY_BLOCK_V1_1)}


@contextmanager
def project_lock(root):
    """POSIX-only advisory lock via fcntl.flock; non-POSIX runs without cross-process locking."""
    if fcntl is None:
        print(
            "ESES WARNING: process lock unavailable on non-POSIX platform (no fcntl); "
            "do not run concurrent ESES write operations on this project",
            file=sys.stderr,
        )
        yield
        return
    lock_name = "eses-" + digest(str(root).encode("utf-8"))[:16] + ".lock"
    lock_path = Path(tempfile.gettempdir()) / lock_name
    with open(lock_path, "a+b") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError(
                "another ESES operation is in progress for this project"
            ) from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def render_block(snippet):
    if START in snippet or END in snippet:
        raise ValueError("integration/AGENTS.md must not contain ESES markers")
    body = snippet.strip()
    if not body:
        raise ValueError("integration/AGENTS.md must not be empty")
    return START + b"\n" + body + b"\n" + END + b"\n"


def git(repo_root, *args):
    return subprocess.check_output(["git", "-C", str(repo_root), *args])


def source(repo_root=None):
    src = Path(repo_root) if repo_root else ROOT
    if git(src, "status", "--porcelain", "--untracked-files=normal").strip():
        raise ValueError("ESES checkout must be clean")
    sha = git(src, "rev-parse", "HEAD").decode("utf-8").strip()
    raw_paths = git(src, "ls-tree", "-r", "--name-only", "-z", sha).decode("utf-8")
    paths = [p for p in raw_paths.split("\0") if p]
    if any(p.startswith("skills/") for p in paths):
        raise ValueError("legacy skills directory must not be distributed")
    selected = [
        p
        for p in paths
        if p in TOP_DOCS or (p.startswith(DOC_DIRS) and p.endswith(".md"))
    ]
    docs = {".eses/" + p: git(src, "show", sha + ":" + p) for p in selected}
    missing = REQUIRED_DOCS - set(docs)
    if missing:
        raise ValueError("missing required source docs: " + ", ".join(sorted(missing)))
    idx = json.loads(docs[".eses/index.json"].decode("utf-8"))
    version = idx["version"]
    rules = idx.get("rules")
    if (
        not isinstance(version, str)
        or not version.strip()
        or not isinstance(rules, list)
        or not rules
    ):
        raise ValueError("invalid index.json metadata")
    for rule in rules:
        rule_doc = ".eses/" + rule["path"]
        if rule_doc not in docs:
            raise ValueError("rule path missing from source docs: " + rule["path"])
    block = render_block(docs[".eses/integration/AGENTS.md"])
    return sha, version, docs, block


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


def extract_block(data, name):
    if data.count(START) != 1 or data.count(END) != 1:
        raise ValueError("modified instruction block: " + name)
    start_idx = data.index(START)
    end_idx = data.index(END) + len(END)
    if end_idx < start_idx:
        raise ValueError("modified instruction block: " + name)
    if data[end_idx : end_idx + 2] == b"\r\n":
        end_idx += 2
    elif data[end_idx : end_idx + 1] == b"\n":
        end_idx += 1
    return start_idx, end_idx, data[start_idx:end_idx]


def manifest(root, reader=None):
    get_bytes = reader or (lambda n: read(root, n))
    raw = get_bytes(MANIFEST)
    if raw is None:
        if safe(root, ".eses").exists():
            raise ValueError("unmanaged .eses directory; migrate manually")
        return None
    m = json.loads(raw.decode("utf-8"))
    if m["format"] != 1 or not m["agents"] or not set(m["agents"]) <= set(AGENTS):
        raise ValueError("invalid manifest")
    if set(m["entries"]) != {AGENTS[a] for a in m["agents"]}:
        raise ValueError("invalid entry set")
    if "block_sha256" in m and (
        not isinstance(m["block_sha256"], str) or len(m["block_sha256"]) != 64
    ):
        raise ValueError("invalid block_sha256")
    if "added_newlines" in m:
        added = m["added_newlines"]
        if (
            not isinstance(added, list)
            or len(added) != len(set(added))
            or not set(added) <= set(m["entries"])
        ):
            raise ValueError("invalid added_newlines")
    for name in m["files"]:
        if not name.startswith(".eses/") or name == MANIFEST:
            raise ValueError("invalid managed path")
        safe(root, name)
    return m


def verify(root, m, reader=None):
    if not m:
        raise ValueError("ESES not installed")
    get_bytes = reader or (lambda n: read(root, n))
    actual = set()
    for p in safe(root, ".eses").rglob("*"):
        if p.is_symlink():
            raise ValueError("symlink in .eses")
        if p.is_file():
            actual.add(p.relative_to(root).as_posix())
    if actual != set(m["files"]) | {MANIFEST}:
        raise ValueError("unexpected or missing managed files")
    for name, expected in m["files"].items():
        if digest(get_bytes(name)) != expected:
            raise ValueError("modified managed file: " + name)
    expected_block_sha = m.get("block_sha256")
    for name in m["entries"]:
        data = get_bytes(name)
        if data is None:
            raise ValueError("missing instruction file: " + name)
        _, _, block = extract_block(data, name)
        actual_sha = digest(block)
        if expected_block_sha is not None:
            if actual_sha != expected_block_sha:
                raise ValueError("modified instruction block: " + name)
        elif actual_sha not in LEGACY_BLOCK_SHAS:
            raise ValueError("modified instruction block: " + name)


def plan(root, action, agents, source_root=None):
    snapshot = {}

    def peek(name):
        if name not in snapshot:
            snapshot[name] = read(root, name)
        return snapshot[name]

    old = manifest(root, reader=peek)
    if old:
        verify(root, old, reader=peek)
    if action == "uninstall":
        if not old:
            raise ValueError("not installed")
        added_newlines = set(old.get("added_newlines", []))
        changes = {p: None for p in old["files"]}
        for name, created in old["entries"].items():
            data = peek(name)
            start_idx, end_idx, _ = extract_block(data, name)
            before, after = data[:start_idx], data[end_idx:]
            if name in added_newlines and before.endswith(b"\n") and not after:
                before = before[:-1]
            remaining = before + after
            changes[name] = None if created and not remaining else remaining
        changes[MANIFEST] = None
        diff_changes = {p: b for p, b in changes.items() if peek(p) != b}
        return ChangePlan(
            diff_changes,
            {p: snapshot[p] for p in diff_changes},
            expect_no_eses_dir=False,
        )
    sha, version, docs, block = source(source_root)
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
    added_newlines = []
    if old:
        changes.update({p: None for p in old["files"] if p not in docs})
        entries = old["entries"]
        added_newlines = sorted(old.get("added_newlines", []))
        for name in entries:
            data = peek(name)
            start_idx, end_idx, _ = extract_block(data, name)
            changes[name] = data[:start_idx] + block + data[end_idx:]
    else:
        for agent in agents:
            name = AGENTS[agent]
            data = peek(name)
            if data and (START in data or END in data):
                raise ValueError("existing ESES marker: " + name)
            entries[name] = data is None
            if not data:
                prefix = b""
            elif data.endswith(b"\n"):
                prefix = data
            else:
                prefix = data + b"\n"
                added_newlines.append(name)
            changes[name] = prefix + block
        added_newlines.sort()
    m = {
        "format": 1,
        "version": version,
        "commit": sha,
        "agents": agents,
        "entries": entries,
        "added_newlines": added_newlines,
        "block_sha256": digest(block),
        "files": {p: digest(b) for p, b in docs.items()},
    }
    changes[MANIFEST] = (json.dumps(m, indent=2, sort_keys=True) + "\n").encode("utf-8")
    diff_changes = {p: b for p, b in changes.items() if peek(p) != b}
    return ChangePlan(
        diff_changes,
        {p: snapshot[p] for p in diff_changes},
        expect_no_eses_dir=(old is None),
    )


def format_diff(root, changes):
    lines = []
    for name in sorted(changes):
        new_data = changes[name]
        old_data = read(root, name)
        if old_data is None:
            lines.append(f"ADD {name} ({len(new_data)} bytes)")
        elif new_data is None:
            lines.append(f"DELETE {name}")
        else:
            old_lines = old_data.decode("utf-8", errors="replace").splitlines(keepends=True)
            new_lines = new_data.decode("utf-8", errors="replace").splitlines(keepends=True)
            diff_lines = difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile="a/" + name,
                tofile="b/" + name,
            )
            lines.extend(line.rstrip("\n") for line in diff_lines)
    return "\n".join(lines)


def write(root, name, data):
    p = safe(root, name)
    if data is None:
        p.unlink(missing_ok=True)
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


def create_missing_dirs(root, p, created_dirs):
    missing = []
    cur = p.parent
    while cur != root and not cur.exists():
        missing.append(cur)
        cur = cur.parent
    for d in reversed(missing):
        try:
            d.mkdir()
            created_dirs.add(d)
        except FileExistsError:
            pass


def deleted_eses_dirs(root, changes):
    eses_root = root / ".eses"
    dirs = set()
    for name, data in changes.items():
        if data is None and name.startswith(".eses/"):
            cur = (root / name).parent
            while cur != root:
                dirs.add(cur)
                if cur == eses_root:
                    break
                cur = cur.parent
    return dirs


def cleanup_dirs(dirs):
    for d in sorted(dirs, key=lambda x: len(x.parts), reverse=True):
        if d.is_dir() and not d.is_symlink() and not any(d.iterdir()):
            d.rmdir()


def apply(root, changes, before=None):
    if not changes:
        return
    if before is None:
        if isinstance(changes, ChangePlan):
            before = changes.before
        else:
            raise ValueError("apply requires pre-change snapshot from plan()")
    expect_no_eses_dir = (
        isinstance(changes, ChangePlan) and changes.expect_no_eses_dir
    )
    if expect_no_eses_dir and (root / ".eses").exists():
        raise ValueError("concurrent change: .eses")
    for p in changes:
        if p not in before:
            raise ValueError("missing snapshot for path: " + p)
        if read(root, p) != before[p]:
            raise ValueError("concurrent change: " + p)

    def sort_key(path):
        if path == MANIFEST:
            return (2, path)
        if path.startswith(".eses/"):
            return (0, path)
        return (1, path)

    ordered = sorted(changes, key=sort_key)
    done = []
    created_dirs = set()
    try:
        for p in ordered:
            if read(root, p) != before[p]:
                raise ValueError("concurrent change: " + p)
            if changes[p] is not None:
                create_missing_dirs(root, safe(root, p), created_dirs)
            write(root, p, changes[p])
            done.append(p)
    except Exception as exc:
        conflicts = []
        incomplete = []
        for p in reversed(done):
            try:
                current = read(root, p)
                if current != changes[p]:
                    conflicts.append(p)
                    continue
                write(root, p, before[p])
            except Exception as rb_exc:
                incomplete.append(f"{p} ({rb_exc})")
        cleanup_dirs(created_dirs)
        if conflicts or incomplete:
            parts = [f"apply failed ({exc}); rollback incomplete"]
            if conflicts:
                parts.append(
                    "preserved externally modified files: " + ", ".join(conflicts)
                )
            if incomplete:
                parts.append("unrecovered files: " + ", ".join(incomplete))
            raise ValueError("; ".join(parts)) from exc
        raise
    else:
        cleanup_dirs(created_dirs | deleted_eses_dirs(root, changes))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["init", "status", "check", "diff", "update", "uninstall"]
    )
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
            print(
                json.dumps(
                    {k: m[k] for k in ("version", "commit", "agents")},
                    ensure_ascii=False,
                )
            )
            print("PASS: document integrity and managed instruction blocks only")
            return
        if args.dry_run or args.action == "diff":
            changes = plan(
                root, "update" if args.action == "diff" else args.action, agents
            )
            if not changes:
                print("No changes")
            elif args.action == "diff":
                print(format_diff(root, changes))
            else:
                for name in sorted(changes):
                    print(("DELETE" if changes[name] is None else "WRITE"), name)
            return
        with project_lock(root):
            changes = plan(root, args.action, agents)
            if not changes:
                print("No changes")
            else:
                for name in sorted(changes):
                    print(("DELETE" if changes[name] is None else "WRITE"), name)
                apply(root, changes)
    except (ValueError, OSError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, "ESES: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
