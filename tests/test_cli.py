import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import eses


def git_run(cwd, *args):
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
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
            "1.3.0",
            "遵循 .eses/ 规范；记录 PASS/FAIL/N/A/UNVERIFIED。\n",
            {"standards/old-only.md": "# old\n"},
        )
        git_run(self.repo, "add", ".")
        git_run(self.repo, "commit", "-m", "v1.3.0")

    def install(self, agents=None):
        changes = eses.plan(self.proj, "init", agents, source_root=self.repo)
        eses.apply(self.proj, changes)

    def test_roundtrip_and_missing_trailing_newline(self):
        agents_file = self.proj / "AGENTS.md"
        agents_file.write_bytes(b"original without newline")
        self.install()
        m = eses.manifest(self.proj)
        self.assertIn("block_sha256", m)
        eses.verify(self.proj, m)
        self.assertIn(b"PASS/FAIL/N/A/UNVERIFIED", agents_file.read_bytes())
        # Idempotent second init
        self.assertEqual(eses.plan(self.proj, "init", None, source_root=self.repo), {})

        eses.apply(
            self.proj, eses.plan(self.proj, "uninstall", None, source_root=self.repo)
        )
        self.assertEqual(agents_file.read_bytes(), b"original without newline\n")
        self.assertFalse((self.proj / ".eses").exists())
        self.assertFalse((self.proj / "CLAUDE.md").exists())
        self.assertFalse((self.proj / "GEMINI.md").exists())

    def test_block_and_file_drift_detected(self):
        self.install(agents=["codex"])
        (self.proj / ".eses/CONSTITUTION.md").write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            eses.verify(self.proj, eses.manifest(self.proj))

        # Fresh project to test managed instruction block tampering
        self.setUp()
        self.install(agents=["codex"])
        p = self.proj / "AGENTS.md"
        p.write_bytes(p.read_bytes().replace(b"PASS/FAIL", b"HACKED"))
        with self.assertRaises(ValueError):
            eses.verify(self.proj, eses.manifest(self.proj))

    def test_upgrade_updates_managed_block_and_deletes_removed_docs(self):
        agents_file = self.proj / "AGENTS.md"
        agents_file.write_bytes(b"# Project Header\n")
        self.install(agents=["codex"])
        # User appends custom note after managed block
        agents_file.write_bytes(agents_file.read_bytes() + b"\n# User Footer\n")
        eses.verify(self.proj, eses.manifest(self.proj))

        # Commit a new ESES version that changes integration/AGENTS.md and removes old-only.md
        (self.repo / "standards/old-only.md").unlink()
        init_fake_eses_repo(
            self.repo,
            "1.4.0",
            "遵循 .eses/ v1.4 规范；按 L1/L2/L3 输出 PASS/FAIL/N/A/UNVERIFIED。\n",
            {"modules/ai-engineering.md": "# AI\n"},
        )
        git_run(self.repo, "add", "-A")
        git_run(self.repo, "commit", "-m", "v1.4.0")

        # init must reject version drift
        with self.assertRaises(ValueError):
            eses.plan(self.proj, "init", None, source_root=self.repo)

        # diff must output unified diff without mutating project
        changes = eses.plan(self.proj, "update", None, source_root=self.repo)
        diff_text = eses.format_diff(self.proj, changes)
        self.assertIn("DELETE .eses/standards/old-only.md", diff_text)
        self.assertIn("ADD .eses/modules/ai-engineering.md", diff_text)
        self.assertIn("--- a/AGENTS.md", diff_text)
        self.assertIn("+++ b/AGENTS.md", diff_text)
        self.assertEqual(eses.manifest(self.proj)["version"], "1.3.0")

        # Apply update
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

    def test_legacy_v1_1_manifest_upgrades_cleanly(self):
        # Simulate a project installed with v1.1/v1.2 (no block_sha256, old BLOCK text)
        doc_bytes = b"# Old Constitution\n"
        (self.proj / ".eses").mkdir()
        (self.proj / ".eses/CONSTITUTION.md").write_bytes(doc_bytes)
        (self.proj / "AGENTS.md").write_bytes(b"team rules\n" + eses.LEGACY_BLOCK_V1_1)
        legacy_manifest = {
            "format": 1,
            "version": "1.2.0",
            "commit": "0" * 40,
            "agents": ["codex"],
            "entries": {"AGENTS.md": False},
            "files": {".eses/CONSTITUTION.md": eses.digest(doc_bytes)},
        }
        (self.proj / ".eses/manifest.json").write_text(
            json.dumps(legacy_manifest, indent=2) + "\n", encoding="utf-8"
        )

        # Must pass verify and upgrade smoothly to v1.3.0
        eses.verify(self.proj, eses.manifest(self.proj))
        changes = eses.plan(self.proj, "update", None, source_root=self.repo)
        eses.apply(self.proj, changes)
        m = eses.manifest(self.proj)
        self.assertEqual(m["version"], "1.3.0")
        self.assertIn("block_sha256", m)
        eses.verify(self.proj, m)
        content = (self.proj / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(content.startswith("team rules\n"))
        self.assertIn("PASS/FAIL/N/A/UNVERIFIED", content)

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
