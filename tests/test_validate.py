import importlib.util
import re
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "eses_validate", ROOT / "checks" / "validate.py"
)
validate_mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validate_mod)


class ValidatorTest(unittest.TestCase):
    def copy_repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dst = Path(tmp.name) / "eses"
        shutil.copytree(
            ROOT,
            dst,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"),
        )
        return dst

    def test_live_repository_passes(self):
        summary = validate_mod.validate(ROOT)
        self.assertTrue(summary.startswith("PASS:"))

    def test_empty_field_content_rejected_for_every_required_marker(self):
        for marker in validate_mod.REQUIRED_MARKERS:
            with self.subTest(marker=marker):
                repo = self.copy_repo()
                target = repo / "standards" / "architecture.md"
                text = target.read_text(encoding="utf-8")
                # Replace first rule's field value with blank line
                pattern = re.compile(r"(?m)^" + re.escape(marker) + r"[^\n]*$")
                mutated, count = pattern.subn(marker + "   ", text, count=1)
                self.assertEqual(count, 1)
                target.write_text(mutated, encoding="utf-8")
                with self.assertRaises(SystemExit) as ctx:
                    validate_mod.validate(repo)
                self.assertIn("empty content", str(ctx.exception))

    def test_placeholder_only_field_content_rejected(self):
        repo = self.copy_repo()
        target = repo / "standards" / "architecture.md"
        text = target.read_text(encoding="utf-8")
        mutated = re.sub(r"(?m)^\*\*MUST：\*\*[^\n]*$", "**MUST：** ---", text, count=1)
        target.write_text(mutated, encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            validate_mod.validate(repo)
        self.assertIn("empty content", str(ctx.exception))

    def test_empty_acceptance_before_trailing_section_rejected(self):
        # ESES-OPT-006 is followed by '## 来源与适配'; empty **验收：** must not absorb trailing section
        repo = self.copy_repo()
        target = repo / "modules" / "autonomous-optimization.md"
        text = target.read_text(encoding="utf-8")
        mutated = text.replace(
            "**验收：** 完整证据链、最终复验记录、通过/失败/待验证结论。",
            "**验收：**",
            1,
        )
        self.assertNotEqual(mutated, text)
        target.write_text(mutated, encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            validate_mod.validate(repo)
        self.assertIn("empty content", str(ctx.exception))

    def test_duplicate_marker_rejected(self):
        repo = self.copy_repo()
        target = repo / "standards" / "architecture.md"
        text = target.read_text(encoding="utf-8")
        mutated = text.replace(
            "**MUST NOT：** 不得在控制器或多个入口复制业务决策。",
            "**MUST NOT：** 不得在控制器或多个入口复制业务决策。\n\n**MUST NOT：** 重复字段。",
            1,
        )
        target.write_text(mutated, encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            validate_mod.validate(repo)
        self.assertIn("duplicate", str(ctx.exception))

    def test_unindexed_rule_heading_rejected(self):
        repo = self.copy_repo()
        target = repo / "standards" / "architecture.md"
        extra = (
            "\n## ESES-ARC-099 未登记规则\n\n"
            "**触发条件：** 任意变更。\n\n"
            "**MUST：** 必须登记。\n\n"
            "**MUST NOT：** 不得遗漏。\n\n"
            "**验收：** 检查索引。\n"
        )
        target.write_text(target.read_text(encoding="utf-8") + extra, encoding="utf-8")
        with self.assertRaises(SystemExit) as ctx:
            validate_mod.validate(repo)
        self.assertIn("missing from index.json", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
