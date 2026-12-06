"""review_preflight.py 单元测试：强制 TDD 升级、越界检测、旧档案兼容与高危静态扫描。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = KIT_ROOT / "scripts"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


class TestReviewPreflight(unittest.TestCase):
    def test_tdd_keyword_scope_creep_and_static_hazards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "src").mkdir()
            (repo / "src" / "Hello.java").write_text("class Hello {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            # 使用旧文件名 zengbh-profile.md 顺带测兼容告警与 mandatory_tdd_paths
            (repo / ".agent").mkdir()
            (repo / ".agent" / "zengbh-profile.md").write_text(
                "- `mandatory_tdd_paths`: `billing,wallet`\n", encoding="utf-8"
            )
            spec = repo / ".agent" / "spec.md"
            spec.write_text(
                "状态：开发中 2026-12-06\n## 3. 改动清单\n"
                "- [低] `src/billing/BillCalc.java`：调整账单字段。\n"
                "- [中] `src/OrderMapper.xml`：新增查询。\n",
                encoding="utf-8",
            )

            # 1) 命中 mandatory_tdd_paths + 浮点金额 + 空 catch + DEBUG 残留
            (repo / "src" / "billing").mkdir()
            (repo / "src" / "billing" / "BillCalc.java").write_text(
                "class BillCalc {\n"
                "  double totalAmount = 1.0;\n"
                "  void run() {\n"
                "    System.out.println(\"[DEBUG-a1b2] trace\");\n"
                "    try { } catch (Exception e) {}\n"
                "  }\n"
                "}\n",
                encoding="utf-8",
            )
            # 2) MyBatis ${} 动态拼接
            (repo / "src" / "OrderMapper.xml").write_text(
                "<select>SELECT * FROM orders ORDER BY ${sortCol}</select>\n", encoding="utf-8"
            )
            # 3) 越界未在定稿清单的文件
            (repo / "src" / "Unrelated.py").write_text("x = 1\n", encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "review_preflight.py"),
                    "--workspace", str(repo), "--spec", str(spec), "--strict", "--json",
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            # --strict 命中静态告警应返回 1
            self.assertEqual(proc.returncode, 1)
            report = json.loads(proc.stdout)
            self.assertEqual(report["recommended_tier"], "深度审查")
            self.assertTrue(any("zengbh-profile.md" in w for w in report["warnings"]))

            rules = {f["rule"] for f in report["static_findings"]}
            self.assertTrue({"DEBUG_TAG", "EMPTY_CATCH", "FLOAT_MONEY", "MYBATIS_UNSAFE"}.issubset(rules), rules)

            by_path = {f["path"]: f for f in report["files"]}
            self.assertTrue(any("命中强制TDD范围(billing)" in r for r in by_path["src/billing/BillCalc.java"]["reasons"]))
            self.assertTrue(any("越界" in r for r in by_path["src/Unrelated.py"]["reasons"]))

    def test_low_tier_when_only_doc_changed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "README.md").write_text("v1\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")
            (repo / "README.md").write_text("v2\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "review_preflight.py"), "--workspace", str(repo), "--strict", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0)
            report = json.loads(proc.stdout)
            self.assertEqual(report["recommended_tier"], "轻量快审")

    def test_negative_samples_do_not_false_positive(self) -> None:
        """负样本防误报：普通 double、注释、非空 catch、脱敏/占位密钥与非 Mapper ${} 不得误触发告警。"""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "clean"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "src").mkdir()
            (repo / "src" / "Keep.java").write_text("class Keep {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            (repo / "src" / "Metrics.java").write_text(
                "class Metrics {\n"
                "  double hitRatio = 0.85;\n"
                "  float avgScore = 9.2f;\n"
                "  // double totalAmount = 1.0;\n"
                "  /* try { } catch (Exception e) {} */\n"
                "  String api_key = \"<REDACTED>\";\n"
                "  String password = \"example_placeholder\";\n"
                "  String secret_key = \"${APP_SECRET}\";\n"
                "  void run() {\n"
                "    try { work(); } catch (Exception e) { throw new RuntimeException(e); }\n"
                "  }\n"
                "}\n",
                encoding="utf-8",
            )
            (repo / "src" / "helper.py").write_text(
                "# except Exception: pass\n"
                "def calc(ratio: float) -> float:\n"
                "    try:\n"
                "        return ratio * 2\n"
                "    except ValueError:\n"
                "        raise\n",
                encoding="utf-8",
            )
            (repo / "config.xml").write_text("<ver>${project.version}</ver>\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "review_preflight.py"), "--workspace", str(repo), "--strict", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["static_findings"], [], report["static_findings"])

    def test_merge_base_excludes_unrelated_main_commits(self) -> None:
        """--base 应基于 merge-base 分叉点对比工作区，不把主干新增的同事提交误算为当前分支越界。"""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "src").mkdir()
            (repo / "src" / "Base.java").write_text("class Base {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            _git(repo, "checkout", "-b", "feat/mine")
            (repo / "src" / "Mine.java").write_text("class Mine {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "my feature")

            _git(repo, "checkout", "main")
            (repo / "src" / "Colleague.java").write_text("class Colleague {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "colleague change on main")

            _git(repo, "checkout", "feat/mine")
            # 叠加工作区未提交修改，确保 merge-base..工作区 同时覆盖已提交与未提交改动
            (repo / "src" / "Mine.java").write_text("class Mine { int x = 1; }\n", encoding="utf-8")

            spec = repo / "spec.md"
            spec.write_text("状态：开发中 2026-12-06\n## 3. 改动清单\n- [低] `src/Mine.java`：新增。\n", encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "review_preflight.py"),
                    "--workspace", str(repo), "--base", "main", "--spec", str(spec), "--json",
                ],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            report = json.loads(proc.stdout)
            paths = {f["path"] for f in report["files"]}
            self.assertIn("src/Mine.java", paths)
            self.assertNotIn("src/Colleague.java", paths)

    def test_spec_deltas_fenced_block_and_deleted_doc_file(self) -> None:
        """## Deltas 新增改动不报越界；围栏代码块内假条目不生效；删除 .md 文档不误升 HIGH。"""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "docs").mkdir()
            (repo / "docs" / "old.md").write_text("old doc\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            spec = repo / ".agent" / "spec.md"
            spec.parent.mkdir()
            spec.write_text(
                "状态：开发中 2026-12-06\n"
                "## 3. 改动清单\n"
                "- [中] `src/Core.java`：主改动。\n"
                "```markdown\n"
                "- [低] `src/FakeInFence.java`：示例代码块不应解析。\n"
                "```\n"
                "## Deltas\n"
                "- [2026-12-06] 确认新增 `src/DeltaExtra.java` 处理尾差。\n",
                encoding="utf-8",
            )
            (repo / "src").mkdir()
            (repo / "src" / "Core.java").write_text("class Core {}\n", encoding="utf-8")
            (repo / "src" / "DeltaExtra.java").write_text("class DeltaExtra {}\n", encoding="utf-8")
            (repo / "src" / "FakeInFence.java").write_text("class FakeInFence {}\n", encoding="utf-8")
            (repo / "docs" / "old.md").unlink()

            proc = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "review_preflight.py"),
                    "--workspace", str(repo), "--spec", str(spec), "--json",
                ],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            report = json.loads(proc.stdout)
            by_path = {f["path"]: f for f in report["files"]}
            self.assertTrue(by_path["src/DeltaExtra.java"]["spec_matched"])
            self.assertFalse(any("越界" in r for r in by_path["src/DeltaExtra.java"]["reasons"]))
            self.assertFalse(by_path["src/FakeInFence.java"]["spec_matched"])
            self.assertTrue(any("越界" in r for r in by_path["src/FakeInFence.java"]["reasons"]))
            self.assertEqual(by_path["docs/old.md"]["risk"], "LOW")

    def test_multiline_empty_catch_float_money_and_sql_line_comment(self) -> None:
        """覆盖跨行空 catch/except:pass、多语言 FLOAT_MONEY 词边界（不误报 percent）与 SQL -- 注释豁免。"""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "src").mkdir()
            # 构造非连续 hunk 的已有非空 catch，确认不误报
            (repo / "src" / "Existing.java").write_text(
                "class Existing {\n"
                "  void f() {\n"
                "    try { a(); }\n"
                "    catch (RuntimeException e) {\n"
                "      handle(e);\n"
                "    }\n"
                "  }\n"
                "}\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            # 仅修改 catch 头和右括号，中间 handle(e) 保持未变更（非连续 hunk）
            (repo / "src" / "Existing.java").write_text(
                "class Existing {\n"
                "  void f() {\n"
                "    try { a(); }\n"
                "    catch (Exception e) {\n"
                "      handle(e);\n"
                "    } // end\n"
                "  }\n"
                "}\n",
                encoding="utf-8",
            )
            (repo / "src" / "Pay.java").write_text(
                "class Pay {\n"
                "  double percent = 0.5;\n"
                "  double discountPercent = 0.2;\n"
                "  double feedbackScore = 4.5;\n"
                "  double amountUsd = 1.0;\n"
                "  void run() {\n"
                "    try {\n"
                "      work();\n"
                "    } catch (Exception e) {\n"
                "    }\n"
                "    try {\n"
                "      work();\n"
                "    } catch (Exception e) {\n"
                "      // expected ignore\n"
                "    }\n"
                "    // } catch (Exception e) {\n"
                "    // }\n"
                "  }\n"
                "}\n",
                encoding="utf-8",
            )
            (repo / "src" / "pay.py").write_text(
                "amount: float = 1.0\n"
                "percent: float = 0.5\n"
                "def bad():\n"
                "    try:\n"
                "        run()\n"
                "    except ValueError:\n"
                "        pass\n"
                "def ok():\n"
                "    try:\n"
                "        run()\n"
                "    except ValueError:\n"
                "        pass_count = 1\n",
                encoding="utf-8",
            )
            (repo / "src" / "pay.go").write_text(
                "package pay\n"
                "type Bill struct {\n"
                "    amount float64\n"
                "    percent float64\n"
                "}\n",
                encoding="utf-8",
            )
            (repo / "src" / "query.sql").write_text(
                "-- SELECT * FROM orders ORDER BY ${ignoredCol}\n"
                "SELECT * FROM orders ORDER BY ${realCol};\n",
                encoding="utf-8",
            )

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "review_preflight.py"), "--workspace", str(repo), "--strict", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 1)
            findings = json.loads(proc.stdout)["static_findings"]
            pairs = {(f["path"], f["rule"], f["line"]) for f in findings}
            self.assertEqual(
                pairs,
                {
                    ("src/Pay.java", "FLOAT_MONEY", 5),
                    ("src/Pay.java", "EMPTY_CATCH", 9),
                    ("src/pay.py", "FLOAT_MONEY", 1),
                    ("src/pay.py", "EMPTY_CATCH", 6),
                    ("src/pay.go", "FLOAT_MONEY", 3),
                    ("src/query.sql", "MYBATIS_UNSAFE", 2),
                },
                findings,
            )


if __name__ == "__main__":
    unittest.main()
