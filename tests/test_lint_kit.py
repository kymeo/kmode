"""lint_kit.py 单元测试（含 3 处已补齐门禁漏洞回归用例）。"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = KIT_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
import lint_kit  # noqa: E402


class TestLintKit(unittest.TestCase):
    def test_real_kit_passes_full_lint(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "lint_kit.py"), "--root", str(KIT_ROOT)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_full_mode_fails_when_required_budget_file_missing(self) -> None:
        # 回归漏洞 4.1：非 phase1 模式下缺少 BYTE_BUDGETS 登记文件必须报错
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            errs, _ = lint_kit.check_budgets(root, phase1=False)
            self.assertEqual(len(errs), len(lint_kit.BYTE_BUDGETS))
            self.assertTrue(any("缺少必备文件" in e for e in errs))

            errs_p1, _ = lint_kit.check_budgets(root, phase1=True)
            self.assertEqual(errs_p1, [])

    def test_undefined_profile_key_in_skill_fails(self) -> None:
        # 回归漏洞 4.2：Skill 中引用未定义配置键必须报错
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "templates").mkdir()
            shutil.copy(KIT_ROOT / "templates" / "project-profile.example.md", root / "templates" / "project-profile.example.md")
            skill_dir = root / "skills" / "demo"
            skill_dir.mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: demo\ndescription: test\ndisable-model-invocation: true\n---\n"
                "读取 `ghost_custom_cmd` 和 `profile.missing_flag`。\n",
                encoding="utf-8",
            )
            errs = lint_kit.check_skills_and_profile_keys(root, phase1=True)
            joined = "\n".join(errs)
            self.assertIn("ghost_custom_cmd", joined)
            self.assertIn("missing_flag", joined)

    def test_forbidden_absolute_user_paths_blocked(self) -> None:
        # 回归漏洞 4.3：拦截 Windows/macOS/Linux 用户目录绝对路径泄漏
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "docs").mkdir()
            (root / "docs" / "leak.md").write_text(
                "win: C:\\Users\\alice\\repo\n"
                "mac: /Users/alice/repo\n"
                "linux: /home/bob/repo\n"
                "safe api: /users/123\n",
                encoding="utf-8",
            )
            errs = lint_kit.check_forbidden(root)
            self.assertEqual(len(errs), 3, errs)

    def test_relative_python_script_cmd_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "skills" / "demo").mkdir(parents=True)
            (root / "skills" / "demo" / "SKILL.md").write_text(
                "run `python ../../scripts/zkit.py context`\n", encoding="utf-8"
            )
            errs = lint_kit.check_forbidden(root)
            self.assertTrue(any("python ../../scripts/" in e for e in errs), errs)

    def test_script_limit_and_byte_budget_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "scripts").mkdir()
            for i in range(5):
                (root / "scripts" / f"s{i}.py").write_text("pass\n", encoding="utf-8")
            self.assertEqual(len(lint_kit.collect_scripts(root)), 5)

            (root / "templates").mkdir()
            (root / "templates" / "global-style.example.md").write_text("x" * 1300, encoding="utf-8")
            errs, _ = lint_kit.check_budgets(root, phase1=True)
            self.assertTrue(any("字节超预算" in e for e in errs))

    def test_budget_normalizes_crlf_and_repo_hygiene(self) -> None:
        # CRLF 检出时原始字节超限，但 LF 归一化后仍在 1200 B 以内应放行
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "templates").mkdir()
            lf_content = ("a" * 29 + "\n") * 40  # 30 * 40 = 1200 B (LF)
            crlf_bytes = lf_content.replace("\n", "\r\n").encode("utf-8")  # 1240 B (CRLF)
            target = root / "templates" / "global-style.example.md"
            target.write_bytes(crlf_bytes)
            self.assertGreater(target.stat().st_size, 1200)
            errs, stats = lint_kit.check_budgets(root, phase1=True)
            self.assertEqual(errs, [])
            self.assertEqual(stats[0]["bytes"], 1200)

        # tdd-loop.md 留出 >= 40 B 余量，且 .gitattributes / .gitignore 配置齐全
        tdd_size = lint_kit.lf_byte_size(KIT_ROOT / "references" / "tdd-loop.md")
        tdd_limit = lint_kit.BYTE_BUDGETS["references/tdd-loop.md"]
        self.assertGreaterEqual(tdd_limit - tdd_size, 40, f"余量不足: {tdd_size}/{tdd_limit}")

        gitattributes = (KIT_ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("eol=lf", gitattributes)
        gitignore = (KIT_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("__pycache__/", gitignore)
        self.assertIn("*.pyc", gitignore)

    def test_codex_openai_yaml_explicit_only_enforced(self) -> None:
        cases = [
            ("missing", None, "缺少 Codex 显式触发配置"),
            ("allow_true", "policy:\n  allow_implicit_invocation: true\n", "Codex 显式触发配置无效"),
            ("commented", "policy:\n  # allow_implicit_invocation: false\n", "Codex 显式触发配置无效"),
            ("wrong_parent", "other:\n  allow_implicit_invocation: false\n", "Codex 显式触发配置无效"),
            ("nested_key", "policy:\n  nested:\n    allow_implicit_invocation: false\n", "Codex 显式触发配置无效"),
            ("tab_indent", "policy:\n\tallow_implicit_invocation: false\n", "Codex 显式触发配置无效"),
        ]
        for label, content, expected_msg in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                (root / "templates").mkdir()
                shutil.copy(
                    KIT_ROOT / "templates" / "project-profile.example.md",
                    root / "templates" / "project-profile.example.md",
                )
                skill_dir = root / "skills" / "demo"
                skill_dir.mkdir(parents=True)
                (skill_dir / "SKILL.md").write_text(
                    "---\nname: demo\ndescription: test\ndisable-model-invocation: true\n---\nbody\n",
                    encoding="utf-8",
                )
                if content is not None:
                    agents_dir = skill_dir / "agents"
                    agents_dir.mkdir()
                    (agents_dir / "openai.yaml").write_text(content, encoding="utf-8")
                errs = lint_kit.check_skills_and_profile_keys(root, phase1=True)
                self.assertTrue(any(expected_msg in e for e in errs), (label, errs))

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "templates").mkdir()
            shutil.copy(
                KIT_ROOT / "templates" / "project-profile.example.md",
                root / "templates" / "project-profile.example.md",
            )
            skill_dir = root / "skills" / "demo"
            (skill_dir / "agents").mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\nname: demo\ndescription: test\ndisable-model-invocation: true\n---\nbody\n",
                encoding="utf-8",
            )
            (skill_dir / "agents" / "openai.yaml").write_text(
                "policy:\n  allow_implicit_invocation: false\n",
                encoding="utf-8",
            )
            self.assertEqual(lint_kit.check_skills_and_profile_keys(root, phase1=True), [])


if __name__ == "__main__":
    unittest.main()
