from contextlib import redirect_stderr
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import eses

V1_1_COMMIT = "ce8473f267afad75e25745a5cea76f9206b9e600"
V1_2_COMMIT = "c1aa776122bf3bd6ffab3923e7033aa67e5c3b35"
V1_3_0_COMMIT = "282c925a5381dddbaf6e5eb13be72de22aa4e4ae"


def git_run(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def run_cli(script_path, *args):
    return subprocess.run(
        [sys.executable, str(script_path), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def init_fake_eses_repo(repo_dir, version, agents_text, extra_files=None):
    files = {
        "CONSTITUTION.md": "# Constitution\nESES-ARC-001\n",
        "CHANGELOG.md": f"# Changelog\n## {version}\n",
        "index.json": json.dumps(
            {
                "version": version,
                "rules": [
                    {
                        "id": "ESES-ARC-001",
                        "scope": "core",
                        "title": "职责分离",
                        "path": "standards/architecture.md",
                    }
                ],
                "routing": [{"task": "arch", "rules": ["ESES-ARC-001"]}],
            },
            ensure_ascii=False,
        )
        + "\n",
        "standards/architecture.md": "## ESES-ARC-001 职责分离\n",
        "integration/AGENTS.md": agents_text,
        "integration/acceptance-template.md": "# Acceptance\n",
    }
    if extra_files:
        files.update(extra_files)
    for rel, content in files.items():
        p = repo_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


class InstallerEndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.repo = base / "eses-repo"
        self.repo.mkdir()
        self.proj = base / "biz-project"
        self.proj.mkdir()

        git_run(self.repo, "init")
        git_run(self.repo, "config", "user.email", "ci@example.com")
        git_run(self.repo, "config", "user.name", "CI")
        init_fake_eses_repo(
            self.repo,
            "1.3.1",
            "遵循 .eses/ 规范；记录 PASS/FAIL/N/A/UNVERIFIED。\n",
            {"standards/old-only.md": "# old\n"},
        )
        git_run(self.repo, "add", ".")
        git_run(self.repo, "commit", "-m", "v1.3.1")

    def install(self, agents=None):
        changes = eses.plan(self.proj, "init", agents, source_root=self.repo)
        eses.apply(self.proj, changes)

    def test_roundtrip_strictly_reversible_without_trailing_newline(self):
        agents_file = self.proj / "AGENTS.md"
        original = b"original without newline"
        agents_file.write_bytes(original)
        self.install()
        m = eses.manifest(self.proj)
        self.assertIn("block_sha256", m)
        self.assertEqual(m["added_newlines"], ["AGENTS.md"])
        eses.verify(self.proj, m)
        self.assertIn(b"PASS/FAIL/N/A/UNVERIFIED", agents_file.read_bytes())
        self.assertEqual(eses.plan(self.proj, "init", None, source_root=self.repo), {})

        eses.apply(
            self.proj, eses.plan(self.proj, "uninstall", None, source_root=self.repo)
        )
        self.assertEqual(agents_file.read_bytes(), original)
        self.assertFalse((self.proj / ".eses").exists())
        self.assertFalse((self.proj / "CLAUDE.md").exists())
        self.assertFalse((self.proj / "GEMINI.md").exists())

    def test_roundtrip_without_trailing_newline_survives_update_and_footer(self):
        agents_file = self.proj / "AGENTS.md"
        original = b"no trailing newline"
        agents_file.write_bytes(original)
        self.install(agents=["codex"])

        init_fake_eses_repo(
            self.repo,
            "1.4.0",
            "遵循 .eses/ v1.4；记录 PASS/FAIL/N/A/UNVERIFIED。\n",
        )
        git_run(self.repo, "add", "-A")
        git_run(self.repo, "commit", "-m", "v1.4.0")
        eses.apply(self.proj, eses.plan(self.proj, "update", None, source_root=self.repo))
        self.assertEqual(eses.manifest(self.proj)["added_newlines"], ["AGENTS.md"])
        eses.apply(self.proj, eses.plan(self.proj, "uninstall", None, source_root=self.repo))
        self.assertEqual(agents_file.read_bytes(), original)

        self.install(agents=["codex"])
        footer = b"# Footer\n"
        agents_file.write_bytes(agents_file.read_bytes() + footer)
        eses.apply(self.proj, eses.plan(self.proj, "uninstall", None, source_root=self.repo))
        self.assertEqual(agents_file.read_bytes(), original + b"\n" + footer)

    def test_file_drift_detected(self):
        self.install(agents=["codex"])
        (self.proj / ".eses/CONSTITUTION.md").write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            eses.verify(self.proj, eses.manifest(self.proj))

    def test_block_drift_detected(self):
        self.install(agents=["codex"])
        p = self.proj / "AGENTS.md"
        p.write_bytes(p.read_bytes().replace(b"PASS/FAIL", b"HACKED"))
        with self.assertRaises(ValueError):
            eses.verify(self.proj, eses.manifest(self.proj))

    def test_concurrent_edit_between_plan_and_apply_does_not_overwrite(self):
        # 1. Concurrent edit during init (before apply starts)
        agents_file = self.proj / "AGENTS.md"
        agents_file.write_bytes(b"# Original\n")
        planned = eses.plan(self.proj, "init", ["codex"], source_root=self.repo)
        concurrent_content = b"# Original\n# Added by another agent\n"
        agents_file.write_bytes(concurrent_content)

        with self.assertRaisesRegex(ValueError, "concurrent change"):
            eses.apply(self.proj, planned)
        self.assertEqual(agents_file.read_bytes(), concurrent_content)
        self.assertFalse((self.proj / ".eses").exists())

        # 2. Concurrent edit happening mid-apply (after .eses/ docs started writing)
        planned = eses.plan(self.proj, "init", ["codex"], source_root=self.repo)
        mid_edit = concurrent_content + b"# Mid-apply edit\n"
        real_write = eses.write
        mutated = {"done": False}

        def mutating_write(root, name, data):
            real_write(root, name, data)
            if not mutated["done"] and name.startswith(".eses/"):
                mutated["done"] = True
                agents_file.write_bytes(mid_edit)

        with patch("eses.write", side_effect=mutating_write):
            with self.assertRaisesRegex(ValueError, "concurrent change: AGENTS.md"):
                eses.apply(self.proj, planned)
        self.assertEqual(agents_file.read_bytes(), mid_edit)
        self.assertFalse((self.proj / ".eses").exists())

        # 3. Concurrent edit between plan() and apply() during update
        self.install(agents=["codex"])
        init_fake_eses_repo(
            self.repo,
            "1.4.0",
            "遵循 .eses/ v1.4；记录 PASS/FAIL/N/A/UNVERIFIED。\n",
        )
        git_run(self.repo, "add", "-A")
        git_run(self.repo, "commit", "-m", "v1.4.0")
        update_plan = eses.plan(self.proj, "update", None, source_root=self.repo)
        external_footer = b"\n# Concurrent note during update\n"
        agents_file.write_bytes(agents_file.read_bytes() + external_footer)

        with self.assertRaisesRegex(ValueError, "concurrent change: AGENTS.md"):
            eses.apply(self.proj, update_plan)
        self.assertTrue(agents_file.read_bytes().endswith(external_footer))
        self.assertEqual(eses.manifest(self.proj)["version"], "1.3.1")
        eses.verify(self.proj, eses.manifest(self.proj))

    def test_rollback_preserves_externally_modified_file_and_reports_conflict(self):
        # Scenario A: AGENTS.md modified externally after write, before manifest fails
        agents_file = self.proj / "AGENTS.md"
        agents_file.write_bytes(b"# Original\n")
        planned = eses.plan(self.proj, "init", ["codex"], source_root=self.repo)
        external_edit = b"# Original\n# Added by another agent after AGENTS.md write\n"
        real_write = eses.write

        def edit_then_fail_manifest(root, name, data):
            if name == eses.MANIFEST and data is not None:
                agents_file.write_bytes(external_edit)
                raise OSError("simulated manifest failure")
            real_write(root, name, data)

        with patch("eses.write", side_effect=edit_then_fail_manifest):
            with self.assertRaises(ValueError) as ctx:
                eses.apply(self.proj, planned)

        msg = str(ctx.exception)
        self.assertIn("simulated manifest failure", msg)
        self.assertIn("rollback incomplete", msg)
        self.assertIn("preserved externally modified files", msg)
        self.assertIn("AGENTS.md", msg)
        # Externally modified file must be preserved, while untouched .eses/ files rolled back
        self.assertEqual(agents_file.read_bytes(), external_edit)
        self.assertFalse((self.proj / ".eses").exists())

        # Scenario B: deleted file recreated externally before rollback during update
        self.install(agents=["codex"])
        pre_update_agents = agents_file.read_bytes()
        (self.repo / "standards/old-only.md").unlink()
        init_fake_eses_repo(
            self.repo,
            "1.4.0",
            "遵循 .eses/ v1.4；记录 PASS/FAIL/N/A/UNVERIFIED。\n",
            {"modules/ai-engineering.md": "# AI\n"},
        )
        git_run(self.repo, "add", "-A")
        git_run(self.repo, "commit", "-m", "v1.4.0")
        update_plan = eses.plan(self.proj, "update", None, source_root=self.repo)
        recreated_bytes = b"# Recreated externally during update\n"
        old_only_path = self.proj / ".eses/standards/old-only.md"

        def recreate_deleted_then_fail(root, name, data):
            if name == eses.MANIFEST and data is not None:
                old_only_path.write_bytes(recreated_bytes)
                raise OSError("simulated update manifest failure")
            real_write(root, name, data)

        with patch("eses.write", side_effect=recreate_deleted_then_fail):
            with self.assertRaises(ValueError) as ctx2:
                eses.apply(self.proj, update_plan)

        msg2 = str(ctx2.exception)
        self.assertIn("rollback incomplete", msg2)
        self.assertIn(".eses/standards/old-only.md", msg2)
        self.assertEqual(old_only_path.read_bytes(), recreated_bytes)
        self.assertEqual(agents_file.read_bytes(), pre_update_agents)
        self.assertFalse((self.proj / ".eses/modules").exists())

    def test_cleanup_preserves_preexisting_empty_directories(self):
        self.install(agents=["codex"])
        preexisting = self.proj / ".eses/preexisting_empty/sub"
        preexisting.mkdir(parents=True)

        # Case A: failed update creates .eses/modules/ then rolls back -> removes modules/, keeps preexisting
        (self.repo / "standards/old-only.md").unlink()
        init_fake_eses_repo(
            self.repo,
            "1.4.0",
            "遵循 .eses/ v1.4；记录 PASS/FAIL/N/A/UNVERIFIED。\n",
            {"modules/ai-engineering.md": "# AI\n"},
        )
        git_run(self.repo, "add", "-A")
        git_run(self.repo, "commit", "-m", "v1.4.0")
        update_plan = eses.plan(self.proj, "update", None, source_root=self.repo)
        real_write = eses.write

        def fail_manifest(root, name, data):
            if name == eses.MANIFEST and data is not None:
                raise OSError("simulated manifest failure")
            real_write(root, name, data)

        with patch("eses.write", side_effect=fail_manifest):
            with self.assertRaises(OSError):
                eses.apply(self.proj, update_plan)

        self.assertFalse((self.proj / ".eses/modules").exists())
        self.assertTrue(preexisting.is_dir())
        eses.verify(self.proj, eses.manifest(self.proj))

        # Case B: successful update still preserves preexisting empty dirs
        eses.apply(self.proj, eses.plan(self.proj, "update", None, source_root=self.repo))
        self.assertTrue((self.proj / ".eses/modules/ai-engineering.md").is_file())
        self.assertTrue(preexisting.is_dir())

        # Case C: uninstall cleans emptied managed subdirs, preserves preexisting empty dirs
        eses.apply(self.proj, eses.plan(self.proj, "uninstall", None, source_root=self.repo))
        self.assertFalse((self.proj / ".eses/standards").exists())
        self.assertFalse((self.proj / ".eses/modules").exists())
        self.assertFalse((self.proj / ".eses/integration").exists())
        self.assertTrue(preexisting.is_dir())

    def test_project_lock_rejects_overlapping_eses_operations(self):
        if eses.fcntl is None:
            self.skipTest("fcntl unavailable on this platform")
        with eses.project_lock(self.proj):
            with self.assertRaisesRegex(ValueError, "another ESES operation"):
                with eses.project_lock(self.proj):
                    pass

    def test_non_posix_lock_emits_explicit_warning(self):
        buf = io.StringIO()
        with patch.object(eses, "fcntl", None):
            with redirect_stderr(buf):
                with eses.project_lock(self.proj):
                    pass
        output = buf.getvalue()
        self.assertIn("non-POSIX", output)
        self.assertIn("process lock unavailable", output)

    def test_mid_apply_failure_rolls_back_empty_eses_and_allows_reinstall(self):
        agents_file = self.proj / "AGENTS.md"
        original = b"# Existing\n"
        agents_file.write_bytes(original)

        # Case A: failure after multiple .eses files & subdirs have been created
        planned = eses.plan(self.proj, "init", ["codex", "claude"], source_root=self.repo)
        real_write = eses.write
        calls = {"n": 0}

        def fail_on_third(root, name, data):
            calls["n"] += 1
            if calls["n"] == 3 and data is not None:
                raise OSError("simulated disk full")
            real_write(root, name, data)

        with patch("eses.write", side_effect=fail_on_third):
            with self.assertRaises(OSError):
                eses.apply(self.proj, planned)

        self.assertFalse((self.proj / ".eses").exists())
        self.assertFalse((self.proj / "CLAUDE.md").exists())
        self.assertEqual(agents_file.read_bytes(), original)

        # Re-install must succeed cleanly without 'unmanaged .eses directory' error
        self.install(agents=["codex", "claude"])
        eses.verify(self.proj, eses.manifest(self.proj))
        eses.apply(self.proj, eses.plan(self.proj, "uninstall", None, source_root=self.repo))

        # Case B: failure inside os.replace on very first file after mkdir created .eses/
        planned = eses.plan(self.proj, "init", ["codex"], source_root=self.repo)
        with patch("eses.os.replace", side_effect=OSError("simulated replace failure")):
            with self.assertRaises(OSError):
                eses.apply(self.proj, planned)

        self.assertFalse((self.proj / ".eses").exists())
        self.assertEqual(agents_file.read_bytes(), original)
        self.install(agents=["codex"])
        eses.verify(self.proj, eses.manifest(self.proj))

        # Case C: failure mid-update after creating a new .eses/modules/ subdir
        init_fake_eses_repo(
            self.repo,
            "1.4.0",
            "遵循 .eses/ v1.4；记录 PASS/FAIL/N/A/UNVERIFIED。\n",
            {"modules/ai-engineering.md": "# AI\n"},
        )
        git_run(self.repo, "add", "-A")
        git_run(self.repo, "commit", "-m", "v1.4.0")
        update_plan = eses.plan(self.proj, "update", None, source_root=self.repo)

        def fail_on_manifest(root, name, data):
            if name == eses.MANIFEST and data is not None:
                raise OSError("simulated manifest write failure")
            real_write(root, name, data)

        with patch("eses.write", side_effect=fail_on_manifest):
            with self.assertRaises(OSError):
                eses.apply(self.proj, update_plan)

        self.assertFalse((self.proj / ".eses/modules").exists())
        self.assertEqual(eses.manifest(self.proj)["version"], "1.3.1")
        eses.verify(self.proj, eses.manifest(self.proj))

    def test_upgrade_updates_managed_block_and_deletes_removed_docs(self):
        agents_file = self.proj / "AGENTS.md"
        agents_file.write_bytes(b"# Project Header\n")
        self.install(agents=["codex"])
        agents_file.write_bytes(agents_file.read_bytes() + b"\n# User Footer\n")
        eses.verify(self.proj, eses.manifest(self.proj))

        (self.repo / "standards/old-only.md").unlink()
        init_fake_eses_repo(
            self.repo,
            "1.4.0",
            "遵循 .eses/ v1.4 规范；按 L1/L2/L3 输出 PASS/FAIL/N/A/UNVERIFIED。\n",
            {"modules/ai-engineering.md": "# AI\n"},
        )
        git_run(self.repo, "add", "-A")
        git_run(self.repo, "commit", "-m", "v1.4.0")

        with self.assertRaises(ValueError):
            eses.plan(self.proj, "init", None, source_root=self.repo)

        changes = eses.plan(self.proj, "update", None, source_root=self.repo)
        diff_text = eses.format_diff(self.proj, changes)
        self.assertIn("DELETE .eses/standards/old-only.md", diff_text)
        self.assertIn("ADD .eses/modules/ai-engineering.md", diff_text)
        self.assertIn("--- a/AGENTS.md", diff_text)
        self.assertIn("+++ b/AGENTS.md", diff_text)
        self.assertEqual(eses.manifest(self.proj)["version"], "1.3.1")

        eses.apply(self.proj, changes)
        m = eses.manifest(self.proj)
        self.assertEqual(m["version"], "1.4.0")
        eses.verify(self.proj, m)
        self.assertFalse((self.proj / ".eses/standards/old-only.md").exists())
        self.assertTrue((self.proj / ".eses/modules/ai-engineering.md").exists())
        updated_agents = agents_file.read_text(encoding="utf-8")
        self.assertIn("# Project Header", updated_agents)
        self.assertIn("v1.4 规范", updated_agents)
        self.assertIn("# User Footer", updated_agents)

    def test_real_git_history_v1_1_to_v1_2_to_v1_3_to_current_upgrade_chain(self):
        for commit in (V1_1_COMMIT, V1_2_COMMIT, V1_3_0_COMMIT):
            proc = subprocess.run(
                ["git", "-C", str(eses.ROOT), "cat-file", "-e", commit + "^{commit}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"Full git history required for upgrade test ({commit} missing; run git fetch --unshallow)",
            )

        base = Path(self.tmp.name)
        hist_repo = base / "hist-eses"
        proj = base / "real-upgrade-proj"
        proj.mkdir()

        git_run(eses.ROOT, "clone", "--no-hardlinks", str(eses.ROOT), str(hist_repo))
        git_run(hist_repo, "config", "user.email", "ci@example.com")
        git_run(hist_repo, "config", "user.name", "CI")

        originals = {
            "AGENTS.md": "# 业务项目 AGENTS\n保留原有 Codex 约定。\n".encode("utf-8"),
            "CLAUDE.md": "# 业务项目 CLAUDE\n保留原有 Claude 约定。\n".encode("utf-8"),
            "GEMINI.md": "# Business GEMINI\nKeep existing Gemini rules.\n".encode("utf-8"),
        }
        for name, content in originals.items():
            (proj / name).write_bytes(content)

        # 1. Install real ESES v1.1.0
        git_run(hist_repo, "checkout", "--detach", V1_1_COMMIT)
        run_cli(hist_repo / "eses.py", "init", "--project", str(proj))
        run_cli(hist_repo / "eses.py", "check", "--project", str(proj))
        m11 = eses.manifest(proj)
        self.assertEqual(m11["version"], "1.1.0")
        self.assertEqual(m11["commit"], V1_1_COMMIT)
        self.assertEqual(len(m11["files"]), 19)

        # 2. Upgrade to real ESES v1.2.0
        git_run(hist_repo, "checkout", "--detach", V1_2_COMMIT)
        run_cli(hist_repo / "eses.py", "update", "--project", str(proj))
        run_cli(hist_repo / "eses.py", "check", "--project", str(proj))
        m12 = eses.manifest(proj)
        self.assertEqual(m12["version"], "1.2.0")
        self.assertEqual(m12["commit"], V1_2_COMMIT)
        self.assertEqual(len(m12["files"]), 20)
        self.assertTrue((proj / ".eses/standards/autonomous-optimization.md").is_file())

        # Append custom user footer after managed block on CLAUDE.md
        claude_footer = "\n## 项目补充说明\n升级不得丢失本段内容。\n".encode("utf-8")
        claude_path = proj / "CLAUDE.md"
        claude_path.write_bytes(claude_path.read_bytes() + claude_footer)
        run_cli(hist_repo / "eses.py", "check", "--project", str(proj))

        # 3. Upgrade to real ESES v1.3.0
        git_run(hist_repo, "checkout", "--detach", V1_3_0_COMMIT)
        diff_12_13 = run_cli(hist_repo / "eses.py", "diff", "--project", str(proj)).stdout
        self.assertIn("DELETE .eses/standards/autonomous-optimization.md", diff_12_13)
        self.assertIn("ADD .eses/modules/autonomous-optimization.md", diff_12_13)
        self.assertIn("ADD .eses/modules/ai-engineering.md", diff_12_13)
        self.assertIn("--- a/AGENTS.md", diff_12_13)
        run_cli(hist_repo / "eses.py", "update", "--project", str(proj))
        run_cli(hist_repo / "eses.py", "check", "--project", str(proj))
        m130 = eses.manifest(proj)
        self.assertEqual(m130["version"], "1.3.0")
        self.assertEqual(m130["commit"], V1_3_0_COMMIT)

        # 4. Commit current working tree of eses.ROOT onto hist_repo and upgrade to current
        git_run(hist_repo, "checkout", "-B", "under-test", V1_3_0_COMMIT)
        for child in list(hist_repo.iterdir()):
            if child.name == ".git":
                continue
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()
        raw_files = git_run(
            eses.ROOT, "ls-files", "--cached", "--others", "--exclude-standard", "-z"
        ).stdout.decode("utf-8")
        for rel in raw_files.split("\0"):
            if not rel or "__pycache__" in rel or rel.endswith(".pyc"):
                continue
            src_file = eses.ROOT / rel
            if src_file.is_file():
                dst_file = hist_repo / rel
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst_file)
        git_run(hist_repo, "add", "-A")
        git_run(hist_repo, "commit", "--allow-empty", "-m", "current under test")

        run_cli(hist_repo / "eses.py", "update", "--project", str(proj))
        run_cli(hist_repo / "eses.py", "check", "--project", str(proj))

        expected_version = json.loads(
            (eses.ROOT / "index.json").read_text(encoding="utf-8")
        )["version"]
        m_cur = eses.manifest(proj)
        self.assertEqual(m_cur["version"], expected_version)
        self.assertIn("block_sha256", m_cur)
        self.assertFalse((proj / ".eses/standards/autonomous-optimization.md").exists())
        self.assertTrue((proj / ".eses/modules/autonomous-optimization.md").is_file())
        self.assertTrue((proj / ".eses/modules/ai-engineering.md").is_file())

        expected_after = {
            "AGENTS.md": b"",
            "CLAUDE.md": claude_footer,
            "GEMINI.md": b"",
        }
        for name, orig_bytes in originals.items():
            raw = (proj / name).read_bytes()
            start_idx, end_idx, block_bytes = eses.extract_block(raw, name)
            self.assertEqual(raw[:start_idx], orig_bytes)
            self.assertEqual(raw[end_idx:], expected_after[name])
            self.assertIn(b"PASS/FAIL/N/A/UNVERIFIED", block_bytes)

        # 5. Uninstall and verify byte-exact restoration of all three host files
        run_cli(hist_repo / "eses.py", "uninstall", "--project", str(proj))
        self.assertFalse((proj / ".eses").exists())
        self.assertEqual((proj / "AGENTS.md").read_bytes(), originals["AGENTS.md"])
        self.assertEqual(
            (proj / "CLAUDE.md").read_bytes(), originals["CLAUDE.md"] + claude_footer
        )
        self.assertEqual((proj / "GEMINI.md").read_bytes(), originals["GEMINI.md"])

    def test_dirty_repo_rejected(self):
        (self.repo / "dirty.txt").write_text("untracked", encoding="utf-8")
        with self.assertRaises(ValueError):
            eses.source(self.repo)

    def test_unmanaged_and_symlink_rejected(self):
        (self.proj / ".eses").mkdir()
        with self.assertRaises(ValueError):
            eses.plan(self.proj, "init", None, source_root=self.repo)

        (self.proj / ".eses").rmdir()
        (self.proj / "AGENTS.md").symlink_to(self.proj / "outside")
        with self.assertRaises(ValueError):
            eses.plan(self.proj, "init", None, source_root=self.repo)

    def test_plan_is_read_only(self):
        eses.plan(self.proj, "init", None, source_root=self.repo)
        self.assertEqual(list(self.proj.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
