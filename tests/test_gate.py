"""gate.py 单元测试（搬运复用 v2 核心回归用例 + v3 证据门禁/信号定档/config 联动）。"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT_ROOT))
import gate  # noqa: E402


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "ci@example.com")
    _git(repo, "config", "user.name", "ci")
    (repo / "README.md").write_text("demo\n", encoding="utf-8", newline="\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")


class TestGateSpec(unittest.TestCase):
    def test_spec_inline_code_todo_non_blocking_and_nested_fence(self) -> None:
        lines = [
            "状态：方案 2026-12-07",
            "# 任务状态流转",
            "## 1. 目标",
            "新增 `TaskStatus.TODO` 到 `TaskStatus.DONE`，不处理 `TBD`。",
            "````markdown",
            "```text",
            "## 伪造标题",
            "这里有 TODO 待定 仅作示例",
            "```",
            "待确认 仍在四反引号围栏内",
            "````",
            "## 2. 业务规则与边界",
            "- 仅允许 ``TODO`` 态发起取消。",
            "## 3. 改动清单",
            "- [高] `src/task/TaskService.java#cancel`：校验前置状态。",
            "  - 补充说明：分布式锁包在事务外层。",
            "## 4. 测试清单",
            "- T01 [单测] `TaskService.cancel`：输入 `TODO` 返回成功。",
            "## 5. 发版顺序",
            "1. 发布服务。",
            "## 非阻塞待确认",
            "- 提示文案待产品确认，默认“已取消”。",
        ]
        res = gate.validate_spec(lines)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["status"], "方案")
        self.assertEqual(res["test_ids"], ["T01"])
        self.assertEqual(len(res["infos"]), 1)

    def test_spec_blocks_core_pending_missing_risk_and_legacy_status_map(self) -> None:
        lines = [
            "状态：方案已定稿 2026-12-06",
            "## 1. 目标",
            "状态 `TODO` 的超时时间待定。",
            "## 2. 业务规则与边界",
            "- 正常。",
            "## 3. 改动清单",
            "- `TaskService.java`：缺少风险标签。",
            "## 4. 测试清单",
            "- T01 单测。",
            "## 5. 发版顺序",
            "1. 发布。",
        ]
        res = gate.validate_spec(lines, file_bytes=16 * 1024)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "方案")
        joined = "\n".join(res["errors"])
        self.assertIn("待定", joined)
        self.assertIn("风险标签", joined)
        self.assertTrue(any("15 KB" in w for w in res["warnings"]))
        self.assertTrue(any("兼容旧状态值" in i for i in res["infos"]))

    def test_checklist_blocks_pending(self) -> None:
        lines = [
            "# 发布 上线清单",
            "## 1. 发版范围",
            "- main",
            "## 2. 上线步骤",
            "1. SQL：保留 `TODO` 枚举，索引策略待确认",
            "## 3. 上线后核对",
            "- 查日志",
            "## 4. 回滚方案",
            "- 回滚镜像",
        ]
        res = gate.validate_checklist(lines)
        self.assertFalse(res["ok"])
        self.assertIn("待确认", res["errors"][0])

    def test_evidence_gate_for_testing_and_released_states(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            spec = d / "demo.md"
            log = d / "demo.log.md"
            base_body = (
                "状态：提测 2026-12-07\n"
                "## 1. 目标\n扣币解锁。\n"
                "## 2. 业务规则与边界\n- 原子更新。\n"
                "## 3. 改动清单\n- [高] `PayService.java`：扣币。\n"
                "## 4. 测试清单\n- T01 扣币成功\n- T02 余额不足\n"
                "## 5. 发版顺序\n1. 发布。\n"
            )
            spec.write_text(base_body, encoding="utf-8")

            # 1) 缺 log 失败
            p1 = subprocess.run([sys.executable, str(KIT_ROOT / "gate.py"), "spec", str(spec), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p1.returncode, 1)
            self.assertTrue(any("缺少过程日志文件" in e for e in json.loads(p1.stdout)["errors"]))

            # 2) log 含否定词“未通过”/“FAIL”不得误判通过，且缺审查结论失败
            log.write_text("- T01 未通过：报错 500\n- T02 PASS 但先 FAIL\n", encoding="utf-8")
            p2 = subprocess.run([sys.executable, str(KIT_ROOT / "gate.py"), "spec", str(spec), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p2.returncode, 1)
            errs = "\n".join(json.loads(p2.stdout)["errors"])
            self.assertIn("T01", errs)
            self.assertIn("T02", errs)
            self.assertIn("审查结论", errs)

            # 3) 裸 PASS 缺少证据锚点 → 拒绝
            log.write_text("- T01 通过：余额扣减正确\n- T02 PASS：返回 needRecharge\n- 审查结论：Gemini 与主控一致通过\n", encoding="utf-8")
            p_no_anchor = subprocess.run([sys.executable, str(KIT_ROOT / "gate.py"), "spec", str(spec), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p_no_anchor.returncode, 1)
            self.assertIn("缺少证据锚点", "\n".join(json.loads(p_no_anchor.stdout)["errors"]))

            # 4) 补齐证据锚点与审查结论 → 通过
            log.write_text(
                "- T01 通过 | cmd=`mvn test -Dtest=PayServiceTest` 余额扣减正确\n"
                "- T02 PASS | http=200 traceId=tr-01 返回 needRecharge\n"
                "- 审查结论：Gemini 与主控一致通过\n",
                encoding="utf-8",
            )
            p3 = subprocess.run([sys.executable, str(KIT_ROOT / "gate.py"), "spec", str(spec), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p3.returncode, 0, p3.stdout + p3.stderr)

            # 5) 提测状态但测试清单无 Txx 编号 → 必须退出 1
            spec.write_text(base_body.replace("- T01 扣币成功\n- T02 余额不足", "- 无编号测例"), encoding="utf-8")
            p4 = subprocess.run([sys.executable, str(KIT_ROOT / "gate.py"), "spec", str(spec), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p4.returncode, 1)
            self.assertTrue(any("Txx" in e for e in json.loads(p4.stdout)["errors"]))

    def test_evidence_last_state_retest_invalidation_and_commit_staleness(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "PayService.java").write_text("class PayService {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add pay")
            sha1 = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()

            (repo / ".agent" / "specs").mkdir(parents=True)
            spec = repo / ".agent" / "specs" / "pay.md"
            log = repo / ".agent" / "specs" / "pay.log.md"
            spec.write_text(
                "状态：提测 2026-12-07\n"
                "## 1. 目标\n扣币。\n"
                "## 2. 业务规则与边界\n- 正常。\n"
                "## 3. 改动清单\n- [低] `src/PayService.java`：扣币。\n"
                "## 4. 测试清单\n- T01 扣币\n- T02 退款\n"
                "## 5. 发版顺序\n1. 发布。\n",
                encoding="utf-8",
            )

            # 先 PASS 后 FAIL → 末态生效必须失败
            log.write_text(
                f"- T01 PASS | commit={sha1} | cmd=`test1`\n"
                f"- T02 PASS | commit={sha1} | cmd=`test2`\n"
                "- T01 FAIL：复测超时\n",
                encoding="utf-8",
            )
            r1 = gate.validate_spec(spec.read_text(encoding="utf-8").splitlines(), spec, workspace=repo)
            self.assertFalse(r1["ok"])
            self.assertTrue(any("末次记录为失败" in e and "T01" in e for e in r1["errors"]))

            # 变更行触发 重测: T02 → 作废旧 PASS
            log.write_text(
                f"- T01 PASS | commit={sha1} | cmd=`test1`\n"
                f"- T02 PASS | commit={sha1} | cmd=`test2`\n"
                "变更 2026-12-07: 调整退款门槛 | 重测: T02 | 范围变更: `src/RefundService.java`\n",
                encoding="utf-8",
            )
            r2 = gate.validate_spec(spec.read_text(encoding="utf-8").splitlines(), spec, workspace=repo)
            self.assertFalse(r2["ok"])
            self.assertTrue(any("作废" in e and "T02" in e for e in r2["errors"]))
            # 同行 范围变更: 须被 parse_spec_changes 识别
            entries = gate.parse_spec_changes(spec)
            self.assertTrue(any("src/RefundService.java" in e["tokens"] for e in entries))

            # 重测 T02 通过后，在同 commit 上通过
            log.write_text(
                log.read_text(encoding="utf-8") + f"- T02 PASS | commit={sha1} | http=200\n",
                encoding="utf-8",
            )
            r3 = gate.validate_spec(spec.read_text(encoding="utf-8").splitlines(), spec, workspace=repo)
            self.assertTrue(r3["ok"], r3["errors"])

            # 仅改文档不触发源码过期
            (repo / "README.md").write_text("updated doc\n", encoding="utf-8")
            r_doc = gate.validate_spec(spec.read_text(encoding="utf-8").splitlines(), spec, workspace=repo)
            self.assertTrue(r_doc["ok"], r_doc["errors"])

            # 改业务源码未重测 → 过期报错；显式豁免后放行
            (repo / "src" / "PayService.java").write_text("class PayService { int x = 1; }\n", encoding="utf-8")
            r4 = gate.validate_spec(spec.read_text(encoding="utf-8").splitlines(), spec, workspace=repo)
            self.assertFalse(r4["ok"])
            self.assertTrue(any("源码已变更" in e for e in r4["errors"]))

            log.write_text(
                log.read_text(encoding="utf-8") + "- 豁免重测: T01, T02（仅改无关注释）\n",
                encoding="utf-8",
            )
            r5 = gate.validate_spec(spec.read_text(encoding="utf-8").splitlines(), spec, workspace=repo)
            self.assertTrue(r5["ok"], r5["errors"])
            self.assertTrue(any("豁免" in i for i in r5["infos"]))


class TestGateDiff(unittest.TestCase):
    def test_static_hazards_scope_whitelist_and_high_risk_signals(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            (repo / ".agent").mkdir()
            spec = repo / ".agent" / "demo.md"
            spec.write_text(
                "状态：开发 2026-12-07\n## 3. 改动清单\n"
                "- [低] `src/BillCalc.java`：账单计算。\n"
                "- [中] `src/OrderMapper.xml`：查询。\n",
                encoding="utf-8",
            )
            log = repo / ".agent" / "demo.log.md"
            log.write_text(
                "- 排查时顺带看了 `src/MentionedOnly.java`，不应放行。\n"
                "- 范围变更: `src/AllowedExtra.java`\n",
                encoding="utf-8",
            )
            (repo / "src").mkdir()
            (repo / "src" / "BillCalc.java").write_text(
                "class BillCalc {\n"
                "  double totalAmount = 1.0;\n"
                "  void run() {\n"
                "    System.out.println(\"[DEBUG-a1b2] trace\");\n"
                "    try { } catch (Exception e) {}\n"
                "  }\n"
                "}\n",
                encoding="utf-8",
            )
            (repo / "src" / "OrderMapper.xml").write_text(
                "<select>SELECT * FROM orders ORDER BY ${sortCol}</select>\n", encoding="utf-8"
            )
            (repo / "src" / "AllowedExtra.java").write_text("class AllowedExtra { int x = 1; }\n", encoding="utf-8")
            (repo / "src" / "MentionedOnly.java").write_text("class MentionedOnly { int x = 1; }\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--spec", str(spec), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 1)
            report = json.loads(proc.stdout)
            self.assertEqual(report["recommended_tier"], "深度审查")
            rules = {f["rule"] for f in report["static_findings"]}
            self.assertTrue({"DEBUG_TAG", "EMPTY_CATCH", "FLOAT_MONEY", "MYBATIS_UNSAFE"}.issubset(rules), rules)
            by_path = {f["path"]: f for f in report["files"]}
            self.assertTrue(by_path["src/AllowedExtra.java"]["spec_matched"])
            self.assertFalse(any("越界" in r for r in by_path["src/AllowedExtra.java"]["reasons"]))
            self.assertFalse(by_path["src/MentionedOnly.java"]["spec_matched"])
            self.assertTrue(any("越界" in r for r in by_path["src/MentionedOnly.java"]["reasons"]))

    def test_high_risk_code_signal_ignores_comments_and_tests(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "Plain.java").write_text(
                "class Plain {\n  // @Transactional BigDecimal setIfAbsent\n  int x = 1;\n}\n", encoding="utf-8"
            )
            (repo / "src" / "PlainTest.java").write_text(
                "class PlainTest { BigDecimal a; }\n", encoding="utf-8"
            )
            p1 = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--json"],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            self.assertEqual(json.loads(p1.stdout)["recommended_tier"], "标准自审")

            (repo / "src" / "TxService.java").write_text(
                "class TxService {\n  @Transactional\n  public void deductCoin() {}\n}\n", encoding="utf-8"
            )
            p2 = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--json"],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            r2 = json.loads(p2.stdout)
            self.assertEqual(r2["recommended_tier"], "深度审查")
            tx = next(f for f in r2["files"] if f["path"] == "src/TxService.java")
            self.assertTrue(any("高危信号" in r and "事务" in r and "资金" in r for r in tx["reasons"]), tx["reasons"])

    def test_negative_samples_multiline_catch_float_money_and_suppressions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "Existing.java").write_text(
                "class Existing {\n  void f() {\n    try { a(); }\n    catch (RuntimeException e) {\n      handle(e);\n    }\n  }\n}\n",
                encoding="utf-8",
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "add existing")

            # 非连续 hunk 不误报空 catch
            (repo / "src" / "Existing.java").write_text(
                "class Existing {\n  void f() {\n    try { a(); }\n    catch (Exception e) {\n      handle(e);\n    } // end\n  }\n}\n",
                encoding="utf-8",
            )
            fake_ghp = "ghp_" + "A1b2C3" * 6
            (repo / "src" / "Pay.java").write_text(
                "class Pay {\n"
                "  double percent = 0.5;\n"
                "  double amountUsd = 1.0;\n"
                "  @SuppressWarnings(\"unchecked\")\n"
                "  void ok() {}\n"
                "  @SuppressWarnings(\"all\")\n"
                "  void bad() {\n"
                "    try { work(); }\n"
                "    catch (Exception e) {\n"
                "    }\n"
                "  }\n"
                "}\n",
                encoding="utf-8",
            )
            (repo / "src" / "pay.py").write_text(
                "amount: float = 1.0\n"
                "percent: float = 0.5\n"
                f"tok = \"{fake_ghp}\"\n"
                "import os  # noqa: E402\n"
                "x = 1  # noqa\n"
                "def bad():\n"
                "    try:\n"
                "        run()\n"
                "    except ValueError:\n"
                "        pass\n",
                encoding="utf-8",
            )
            (repo / "src" / "query.sql").write_text(
                "-- SELECT * FROM orders ORDER BY ${ignoredCol}\n"
                "SELECT * FROM orders ORDER BY ${realCol};\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 1)
            rep = json.loads(proc.stdout)
            pairs = {(f["path"], f["rule"], f["line"]) for f in rep["static_findings"]}
            self.assertEqual(
                pairs,
                {
                    ("src/Pay.java", "FLOAT_MONEY", 3),
                    ("src/Pay.java", "LINT_SUPPRESS", 6),
                    ("src/Pay.java", "EMPTY_CATCH", 9),
                    ("src/pay.py", "FLOAT_MONEY", 1),
                    ("src/pay.py", "HARDCODED_SECRET", 3),
                    ("src/pay.py", "LINT_SUPPRESS", 5),
                    ("src/pay.py", "EMPTY_CATCH", 9),
                    ("src/query.sql", "MYBATIS_UNSAFE", 2),
                },
                rep["static_findings"],
            )
            self.assertEqual(len(rep["suppressions"]), 2)

    def test_worktree_config_fallback_no_base_inheritance_and_quality_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            main_repo = root / "main"
            _init_repo(main_repo)
            (main_repo / ".agent" / "scripts").mkdir(parents=True)
            qg = main_repo / ".agent" / "scripts" / "qg.py"
            qg.write_text("import sys\nprint('QG_FAIL')\nsys.exit(1)\n", encoding="utf-8")
            (main_repo / ".agent" / "config.json").write_text(
                json.dumps({"base": "main", "quality_gate_cmd": f"{sys.executable} .agent/scripts/qg.py"}),
                encoding="utf-8",
            )

            wt = root / "wt"
            _git(main_repo, "worktree", "add", "-b", "feat/wt", str(wt), "main")
            try:
                (wt / "a.txt").write_text("hello\n", encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(wt), "--json"],
                    capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(proc.returncode, 1)
                rep = json.loads(proc.stdout)
                self.assertTrue(any("不继承主仓 base" in w for w in rep["warnings"]))
                self.assertIsNotNone(rep["quality_gate"])
                self.assertFalse(rep["quality_gate"]["ok"])
                self.assertIn("QG_FAIL", rep["quality_gate"]["stdout"])
            finally:
                subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=main_repo, capture_output=True)

    def test_merge_base_excludes_colleague_commits(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            _git(repo, "checkout", "-b", "feat/mine")
            (repo / "Mine.java").write_text("class Mine {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "mine")
            _git(repo, "checkout", "main")
            (repo / "Colleague.java").write_text("class Colleague {}\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "colleague")
            _git(repo, "checkout", "feat/mine")

            proc = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--base", "main", "--json"],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            paths = {f["path"] for f in json.loads(proc.stdout)["files"]}
            self.assertIn("Mine.java", paths)
            self.assertNotIn("Colleague.java", paths)

    def test_staged_only_scans_index_for_pre_commit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            (repo / "A.java").write_text('class A { void f(){ log.info("[DEBUG-ab12] x"); } }\n', encoding="utf-8")
            (repo / "B.java").write_text("class B { void g(){ try { x(); } catch (Exception e) {} } }\n", encoding="utf-8")
            cmd = [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--staged"]

            clean = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(clean.returncode, 0, "未暂存的改动不应被提交前检查拦截")
            self.assertEqual(clean.stdout.strip(), "")

            _git(repo, "add", "A.java")
            hit = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(hit.returncode, 1)
            self.assertIn("DEBUG_TAG A.java:1", hit.stderr)
            self.assertNotIn("B.java", hit.stderr)


class TestGateParity(unittest.TestCase):
    def test_parity_matching_missing_drift_and_same_target_test_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            _git(repo, "checkout", "-b", "feat/mine")
            (repo / "a.txt").write_text("alpha\n", encoding="utf-8", newline="\n")
            _git(repo, "add", "a.txt")
            _git(repo, "commit", "-m", "feat: add a")
            sha_a = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

            (repo / "b.txt").write_text("beta\n", encoding="utf-8", newline="\n")
            _git(repo, "add", "b.txt")
            _git(repo, "commit", "-m", "feat: add b")
            sha_b = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()

            _git(repo, "checkout", "-b", "release/req", "main")
            (repo / "other.txt").write_text("o\n", encoding="utf-8", newline="\n")
            _git(repo, "add", "other.txt")
            subprocess.run(["git", "commit", "--author", "Alice <alice@example.com>", "-m", "other"], cwd=repo, check=True, capture_output=True)
            _git(repo, "cherry-pick", sha_a)

            # 漏提 sha_b → 退出 1；target==test 自动去重
            p1 = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "parity", "--workspace", str(repo), "--base", "main", "--source", "feat/mine", "--target", "release/req", "--test", "release/req", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p1.returncode, 1)
            d1 = json.loads(p1.stdout)
            self.assertIsNone(d1["test"])
            self.assertEqual([x["subject"] for x in d1["missing_in_target"]], ["feat: add b"])

            # 补齐后通过且分拣出 Alice
            _git(repo, "cherry-pick", sha_b)
            p2 = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "parity", "--workspace", str(repo), "--base", "main", "--source", "feat/mine", "--target", "release/req", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p2.returncode, 0)
            d2 = json.loads(p2.stdout)
            self.assertEqual(len(d2["target_mine"]), 2)
            self.assertEqual([x["author"] for x in d2["target_others"]], ["Alice"])


class TestGateDiffQuick(unittest.TestCase):
    def test_quick_channel_passes_small_low_risk_and_escalates_on_count_or_high_risk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            _init_repo(repo)
            (repo / "src").mkdir()
            (repo / "src" / "A.java").write_text("class A { int a = 1; }\n", encoding="utf-8")
            p_ok = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--quick", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stdout + p_ok.stderr)
            self.assertFalse(json.loads(p_ok.stdout)["quick_escalation"]["escalate"])

            # 超过 3 个非测试源码文件 → 退出 1 提示升级
            for name in ("B.java", "C.java", "D.java"):
                (repo / "src" / name).write_text(f"class {name[0]} {{}}\n", encoding="utf-8")
            p_cnt = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--quick", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_cnt.returncode, 1)
            self.assertTrue(json.loads(p_cnt.stdout)["quick_escalation"]["escalate"])

            # 删回 1 个文件但命中高危信号（@Transactional）→ 退出 1 提示升级
            for name in ("B.java", "C.java", "D.java"):
                (repo / "src" / name).unlink()
            (repo / "src" / "A.java").write_text("class A { @Transactional public void go() {} }\n", encoding="utf-8")
            p_hi = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "diff", "--workspace", str(repo), "--quick", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_hi.returncode, 1)
            self.assertTrue(json.loads(p_hi.stdout)["quick_escalation"]["escalate"])


class TestGateContext(unittest.TestCase):
    def test_context_passes_with_brace_refs_and_external_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx = root / ".agent" / "context"
            ctx.mkdir(parents=True)
            (root / ".agent" / "glossary.md").write_text("# 共识\n- 正常条目\n", encoding="utf-8")
            (ctx / "dev-conventions.md").write_text("# 约定\n", encoding="utf-8")
            (ctx / "java-coding-standards.md").write_text("# Java\n", encoding="utf-8")
            (ctx / "env.md").write_text("# 环境\n\n## 速览\n- 摘要\n" + ("a" * 9000), encoding="utf-8")
            (root / "AGENTS.md").write_text(
                "# Demo\n"
                "1. 按需读 `.agent/context/`：主份在 `E:\\other\\.agent\\context\\{java-coding-standards,dev-conventions}.md`，"
                "本仓另有 `env.md`；凭据值在 `E:\\private\\credentials.md`。\n"
                "2. 示例行内代码 `CONFLICT:` 不应误报。\n",
                encoding="utf-8",
            )
            p = subprocess.run(
                [sys.executable, str(KIT_ROOT / "gate.py"), "context", "--workspace", str(root), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            data = json.loads(p.stdout)
            self.assertTrue(data["ok"])
            self.assertEqual(data["dead_pointers"], [])
            self.assertEqual(data["orphan_files"], [])
            self.assertEqual(data["conflicts"], [])
            self.assertEqual(data["missing_summary"], [])

    def test_context_catches_dead_pointer_oversize_glossary_secret_orphan_conflict_and_bak(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ctx = root / ".agent" / "context"
            ctx.mkdir(parents=True)
            (root / ".agent" / "glossary.md").write_text("x" * (9 * 1024), encoding="utf-8")
            (ctx / "live.md").write_text(
                "# Live\nCONFLICT: 会议纪要说 A；原型说 B\n"
                "```yaml\nCONFLICT: 围栏内忽略\n```\n"
                "password = \"RealSecretValue12345\"\n" + ("b" * 9000),
                encoding="utf-8",
            )
            (ctx / "orphan.md").write_text("# Orphan\n", encoding="utf-8")
            (root / ".agent" / "old.md.bak").write_text("backup\n", encoding="utf-8")
            (root / "AGENTS.md").write_text(
                "按需读 `.agent/context/`：`live.md` 与 `missing.md`。\n"
                "另见 .agent/context/ghost.md。\n",
                encoding="utf-8",
            )
            res = gate.validate_context(root)
            self.assertFalse(res["ok"])
            self.assertEqual({d["target"] for d in res["dead_pointers"]}, {"missing.md", "ghost.md"})
            self.assertEqual(res["orphan_files"], ["orphan.md"])
            self.assertEqual(len(res["secrets"]), 1)
            self.assertNotIn("RealSecretValue12345", "\n".join(res["errors"]))
            self.assertEqual(len(res["conflicts"]), 1)
            self.assertEqual(res["bak_files"], [".agent/old.md.bak"])
            self.assertEqual(len(res["missing_summary"]), 1)
            self.assertTrue(any("glossary.md" in e for e in res["errors"]))

    def test_context_missing_agent_dir_is_ok(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            res = gate.validate_context(Path(td))
            self.assertTrue(res["ok"])
            self.assertEqual(res["context_count"], 0)


class TestKitSelfCheck(unittest.TestCase):
    def test_budgets_and_local_links(self) -> None:
        self.assertLessEqual((KIT_ROOT / "SKILL.md").stat().st_size, 4608)
        self.assertLessEqual((KIT_ROOT / "review.md").stat().st_size, 4608)
        for md in KIT_ROOT.glob("*.md"):
            text = md.read_text(encoding="utf-8")
            for target in re.findall(r"\[[^\]]+\]\(([^)#]+)\)", text):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                self.assertTrue((md.parent / target).is_file(), f"死链：{md.name} -> {target}")


if __name__ == "__main__":
    unittest.main()
