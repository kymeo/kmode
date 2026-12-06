"""zkit.py 单元测试（含 3 处已修复缺陷回归用例）。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = KIT_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))
import zkit  # noqa: E402


def _init_git_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "ci@example.com"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "ci"], cwd=repo, check=True, capture_output=True)
    (repo / "README.md").write_text("demo\n", encoding="utf-8", newline="\n")
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)


class TestZkitUnit(unittest.TestCase):
    def test_strip_inline_comment_preserves_embedded_quotes(self) -> None:
        # 回归 Bug 1：裸命令末尾带双引号不得被 .strip('"') 削掉
        raw = 'codex exec -C "{dir}" "{prompt}"'
        self.assertEqual(zkit.strip_inline_comment(raw), raw)

        raw_with_comment = 'codex exec -C "{dir}" "{prompt}" # 派单命令'
        self.assertEqual(zkit.strip_inline_comment(raw_with_comment), raw)

        # 反引号包裹命令含内嵌双引号与行尾注释
        raw_bt = '`gemini -p "{prompt}" --output-format text` # 第二顾问'
        self.assertEqual(zkit.strip_inline_comment(raw_bt), 'gemini -p "{prompt}" --output-format text')

        # URL 锚点不被误截断，但空白后的 # 注释被剥离
        raw_url = "https://example.com/doc#v2 # 联调地址"
        self.assertEqual(zkit.strip_inline_comment(raw_url), "https://example.com/doc#v2")

        # 引号内的 # 不被误截断
        raw_hash_in_quote = 'cmd --tag "#1" # real comment'
        self.assertEqual(zkit.strip_inline_comment(raw_hash_in_quote), 'cmd --tag "#1"')

        # 外层成对空双引号正常返回空串
        self.assertEqual(zkit.strip_inline_comment('"" # 留空'), "")

    def test_validate_spec_ignores_inline_code_todo_and_allows_non_blocking(self) -> None:
        # 回归 Bug 3：行内代码 `TODO` / `TBD` 不得误报
        lines = [
            "状态：方案已定稿 2026-12-06",
            "# 任务状态流转",
            "## 1. 目标",
            "新增 `TaskStatus.TODO` 到 `TaskStatus.DONE` 的转换，不处理 `TBD` 历史常量。",
            "## 2. 业务规则与边界",
            "- 仅允许 ``TODO`` 态发起取消。",
            "## 3. 改动清单",
            "- [高] `src/task/TaskService.java#cancel`：校验前置状态。",
            "## 4. 测试清单",
            "- [单测] `TaskService.cancel`：输入 `TODO` 返回成功。",
            "## 5. 发版顺序",
            "1. 发布服务。",
            "## 非阻塞待确认",
            "- 提示文案待产品确认，默认“已取消”。",
        ]
        res = zkit.validate_spec(lines)
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(len(res["infos"]), 1)

    def test_validate_spec_blocks_core_pending_even_with_inline_code(self) -> None:
        lines = [
            "状态：方案已定稿 2026-12-06",
            "## 1. 目标",
            "状态 `TODO` 的超时时间待定。",
            "## 2. 业务规则与边界",
            "- 正常。",
            "## 3. 改动清单",
            "- `TaskService.java`：缺少风险标签。",
            "## 4. 测试清单",
            "- 单测。",
            "## 5. 发版顺序",
            "1. 发布。",
        ]
        res = zkit.validate_spec(lines)
        self.assertFalse(res["ok"])
        joined = "\n".join(res["errors"])
        self.assertIn("待定", joined)
        self.assertIn("风险标签", joined)

    def test_validate_checklist_blocks_pending(self) -> None:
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
        res = zkit.validate_checklist(lines)
        self.assertFalse(res["ok"])
        self.assertIn("待确认", res["errors"][0])

    def test_parse_profile_kv_skips_fenced_code_blocks(self) -> None:
        text = (
            "- `test_cmd`: `mvn test`\n"
            "- `personal_prefix`: `me/`\n"
            "```markdown\n"
            "- `test_cmd`: `fake-cmd`\n"
            "- **个人分支命名**：`fake/`\n"
            "```\n"
            "~~~\n"
            "- `personal_prefix`: `tilde-fake/`\n"
            "~~~\n"
        )
        kv = zkit.parse_profile_kv(text)
        self.assertEqual(kv["test_cmd"], "mvn test")
        self.assertEqual(kv["personal_prefix"], "me/")

    def test_validate_spec_only_requires_risk_tag_on_top_level_items(self) -> None:
        lines = [
            "状态：方案已定稿 2026-12-06",
            "## 1. 目标",
            "退款扣减。",
            "## 2. 业务规则与边界",
            "- 幂等校验。",
            "## 3. 改动清单",
            "- [高] `src/PayService.java#refund`：新增退款接口。",
            "  - 补充说明：分布式锁包在事务外层。",
            "\t- 兼容说明：老版本忽略新字段。",
            "## 4. 测试清单",
            "- [单测] `PayService.refund`：并发扣减不超退。",
            "## 5. 发版顺序",
            "1. 发布服务。",
        ]
        res = zkit.validate_spec(lines)
        self.assertTrue(res["ok"], res["errors"])

        # 缩进子项中的未决词仍必须被拦截；顶层兄弟项缺标签也必须被拦截
        bad_lines = list(lines)
        bad_lines.insert(8, "  - 尾差承担方待定。")
        bad_lines.insert(10, "- `src/OrderService.java`：缺少风险标签。")
        bad_res = zkit.validate_spec(bad_lines)
        self.assertFalse(bad_res["ok"])
        joined = "\n".join(bad_res["errors"])
        self.assertIn("待定", joined)
        self.assertIn("OrderService.java", joined)


class TestZkitIntegration(unittest.TestCase):
    def test_init_worktree_custom_specs_dir_and_legacy_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo = root / "main-repo"
            wt = root / "wt-repo"
            repo.mkdir()
            _init_git_repo(repo)
            subprocess.run(["git", "worktree", "add", "-b", "feat/demo", str(wt)], cwd=repo, check=True, capture_output=True)
            try:
                # 1. 从 worktree 初始化
                p_init = subprocess.run(
                    [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "init", "--workspace", str(wt), "--json"],
                    capture_output=True, text=True, check=True, encoding="utf-8",
                )
                init_data = json.loads(p_init.stdout)
                self.assertTrue(init_data["exclude_added"])
                self.assertTrue((repo / ".agent" / "profile.md").is_file())

                # 2. 回归 Bug 2：自定义 specs_dir 生效
                custom_specs = repo / "custom" / "specs"
                custom_specs.mkdir(parents=True)
                (custom_specs / "v1-demo.md").write_text("状态：开发中 2026-12-06\n# demo\n", encoding="utf-8")
                (custom_specs / "v0-done.md").write_text("状态：已上线 2026-11-01\n# done\n", encoding="utf-8")
                prof = repo / ".agent" / "profile.md"
                prof.write_text(
                    prof.read_text(encoding="utf-8").replace("`.agent/specs`", "`custom/specs`"),
                    encoding="utf-8",
                )

                p_ctx = subprocess.run(
                    [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(wt), "--json"],
                    capture_output=True, text=True, check=True, encoding="utf-8",
                )
                ctx_data = json.loads(p_ctx.stdout)
                self.assertEqual(Path(ctx_data["specs_dir"]).resolve(), custom_specs.resolve())
                self.assertEqual([s["path"] for s in ctx_data["active_specs"]], ["v1-demo.md"])

                # 3. 向下兼容旧文件名 zengbh-profile.md 并出迁移告警
                prof.rename(repo / ".agent" / "zengbh-profile.md")
                p_legacy = subprocess.run(
                    [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(wt), "--json"],
                    capture_output=True, text=True, check=True, encoding="utf-8",
                )
                legacy_data = json.loads(p_legacy.stdout)
                self.assertTrue(legacy_data["profile"]["is_legacy"])
                self.assertTrue(any("zengbh-profile.md" in w for w in legacy_data["warnings"]))
            finally:
                subprocess.run(["git", "worktree", "remove", "--force", str(wt)], cwd=repo, capture_output=True)

    def test_context_inlines_non_template_glossary_and_caps_8kb(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo"
            repo.mkdir()
            _init_git_repo(repo)
            subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "init", "--workspace", str(repo)],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            # 1) 刚初始化的模板 glossary 不应内联占位内容
            p_empty_json = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(repo), "--json"],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            d_empty = json.loads(p_empty_json.stdout)
            self.assertFalse(d_empty["glossary"]["has_entries"])
            self.assertEqual(d_empty["glossary"]["content"], "")

            p_empty_md = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(repo)],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotIn("### 共识库有效条目", p_empty_md.stdout)

            # 2) 写入真实业务口径（保留模板占位行并包含 `amount < 100` 尖括号），仅输出有效条目
            gl_path = repo / ".agent" / "glossary.md"
            tpl_text = gl_path.read_text(encoding="utf-8")
            gl_path.write_text(
                tpl_text.replace(
                    "| <示例：有效订单> | `orders.status IN (20, 30)` | 不含已退款但未关闭的异常单 |",
                    "| <示例：有效订单> | `orders.status IN (20, 30)` | 不含已退款但未关闭的异常单 |\n"
                    "| 实付订单 | `orders.status = 20` | 仅统计 `amount < 100` 除外场景 |",
                )
                + "\n- **退款尾差**：分摊尾差由平台承担。\n",
                encoding="utf-8",
            )
            p_real = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(repo)],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertIn("### 共识库有效条目", p_real.stdout)
            self.assertIn("实付订单", p_real.stdout)
            self.assertIn("退款尾差", p_real.stdout)
            self.assertNotIn("<示例：有效订单>", p_real.stdout)
            self.assertNotIn("<主题>", p_real.stdout)
            self.assertNotIn("<偏好项>", p_real.stdout)

            # 3) 超 8 KB 时截断在 GLOSSARY_LIMIT_BYTES 内且保留告警
            gl_path.write_text("## 隐性业务口径\n- " + ("口" * 4000) + "\n", encoding="utf-8")
            p_big = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(repo), "--json"],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            d_big = json.loads(p_big.stdout)
            self.assertLessEqual(len(d_big["glossary"]["content"].encode("utf-8")), zkit.GLOSSARY_LIMIT_BYTES)
            self.assertIn("已按 8192 B 上限截断", d_big["glossary"]["content"])
            self.assertTrue(any("8192 B" in w for w in d_big["warnings"]))

    def test_validate_spec_handles_nested_4backtick_fence(self) -> None:
        """4 反引号围栏内嵌 3 反引号示例中的 ## 标题与 TODO 不得误触发校验失败。"""
        lines = [
            "状态：方案已定稿 2026-12-06",
            "## 1. 目标",
            "示例文档如下：",
            "````markdown",
            "```text",
            "## 伪造标题",
            "这里有 TODO 待定 仅作示例",
            "```",
            "待确认 仍在四反引号围栏内",
            "````",
            "## 2. 业务规则与边界",
            "- 正常规则。",
            "## 3. 改动清单",
            "- [低] `src/Demo.java`：新增说明。",
            "## 4. 测试清单",
            "- 单测通过。",
            "## 5. 发版顺序",
            "1. 发布服务。",
        ]
        res = zkit.validate_spec(lines)
        self.assertTrue(res["ok"], res["errors"])

    def test_parity_detects_matching_cherry_pick_missing_and_conflict_drift(self) -> None:
        """zkit.py parity：干净 cherry-pick 判一致并分拣他人提交；漏提或解冲突改写返回退出码 1。"""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "app"
            repo.mkdir()
            _init_git_repo(repo)

            # 个人分支提交 2 个补丁
            subprocess.run(["git", "checkout", "-b", "feat/mine"], cwd=repo, check=True, capture_output=True)
            (repo / "a.txt").write_text("alpha\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "add", "a.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: add a"], cwd=repo, check=True, capture_output=True)
            sha_a = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()

            (repo / "b.txt").write_text("beta\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "add", "b.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: add b"], cwd=repo, check=True, capture_output=True)
            sha_b = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()

            # 共享测试分支：含同事提交 + cherry-pick sha_a & sha_b
            subprocess.run(["git", "checkout", "-b", "test", "main"], cwd=repo, check=True, capture_output=True)
            (repo / "colleague_t.txt").write_text("ct\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "add", "colleague_t.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "other: test branch commit"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "cherry-pick", sha_a, sha_b], cwd=repo, check=True, capture_output=True)

            # 需求分支：含同事提交 + 先只 cherry-pick sha_a（故意漏 sha_b）
            subprocess.run(["git", "checkout", "-b", "release/req", "main"], cwd=repo, check=True, capture_output=True)
            (repo / "colleague_r.txt").write_text("cr\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "add", "colleague_r.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "--author", "Alice <alice@example.com>", "-m", "other: req commit"],
                cwd=repo, check=True, capture_output=True,
            )
            subprocess.run(["git", "cherry-pick", sha_a], cwd=repo, check=True, capture_output=True)

            p_miss = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "zkit.py"), "parity",
                    "--workspace", str(repo), "--base", "main",
                    "--source", "feat/mine", "--target", "release/req", "--test", "test", "--json",
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_miss.returncode, 1, p_miss.stdout + p_miss.stderr)
            d_miss = json.loads(p_miss.stdout)
            self.assertFalse(d_miss["ok"])
            self.assertEqual([x["subject"] for x in d_miss["missing_in_target"]], ["feat: add b"])
            self.assertEqual(d_miss["missing_in_test"], [])

            # 补齐 sha_b 后应返回 0 且正确分拣本需求/他人提交
            subprocess.run(["git", "cherry-pick", sha_b], cwd=repo, check=True, capture_output=True)
            p_ok = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "zkit.py"), "parity",
                    "--workspace", str(repo), "--base", "main",
                    "--source", "feat/mine", "--target", "release/req", "--test", "test", "--json",
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_ok.returncode, 0, p_ok.stdout + p_ok.stderr)
            d_ok = json.loads(p_ok.stdout)
            self.assertTrue(d_ok["ok"])
            self.assertEqual(len(d_ok["target_mine"]), 2)
            self.assertEqual([x["author"] for x in d_ok["target_others"]], ["Alice"])

            # 模拟解冲突改写：新建分支把 b.txt 内容改掉，patch-id 必须失配返回 1
            subprocess.run(["git", "checkout", "-b", "release/drifted", "main"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "cherry-pick", sha_a], cwd=repo, check=True, capture_output=True)
            (repo / "b.txt").write_text("beta-altered-in-conflict\n", encoding="utf-8", newline="\n")
            subprocess.run(["git", "add", "b.txt"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "feat: add b"], cwd=repo, check=True, capture_output=True)
            p_drift = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "zkit.py"), "parity",
                    "--workspace", str(repo), "--base", "main",
                    "--source", "feat/mine", "--target", "release/drifted",
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_drift.returncode, 1)
            self.assertIn("feat: add b", p_drift.stdout)

    def test_worktree_own_profile_resolves_relative_specs_dir_locally(self) -> None:
        """子 worktree 拥有独立 .agent/profile.md 时，相对路径 specs_dir 应解析到该 worktree 而非主仓。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            main_repo = root / "main"
            main_repo.mkdir()
            _init_git_repo(main_repo)

            (main_repo / ".agent" / "specs").mkdir(parents=True)
            (main_repo / ".agent" / "profile.md").write_text("- `specs_dir`: `.agent/specs`\n", encoding="utf-8")
            (main_repo / ".agent" / "specs" / "main-only.md").write_text("状态：开发中 2026-12-06\n", encoding="utf-8")

            wt_own = root / "wt-own"
            subprocess.run(["git", "worktree", "add", "-b", "feat/own", str(wt_own), "main"], cwd=main_repo, check=True, capture_output=True)
            (wt_own / ".agent" / "specs").mkdir(parents=True)
            (wt_own / ".agent" / "profile.md").write_text("- `specs_dir`: `.agent/specs`\n", encoding="utf-8")
            (wt_own / ".agent" / "specs" / "wt-spec.md").write_text("状态：待提测 2026-12-06\n", encoding="utf-8")

            wt_inherit = root / "wt-inherit"
            subprocess.run(["git", "worktree", "add", "-b", "feat/inherit", str(wt_inherit), "main"], cwd=main_repo, check=True, capture_output=True)

            p_own = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(wt_own), "--json"],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            d_own = json.loads(p_own.stdout)
            self.assertEqual(Path(d_own["specs_dir"]).resolve(), (wt_own / ".agent" / "specs").resolve())
            self.assertEqual([s["path"] for s in d_own["active_specs"]], ["wt-spec.md"])

            p_inh = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "zkit.py"), "context", "--workspace", str(wt_inherit), "--json"],
                check=True, capture_output=True, text=True, encoding="utf-8",
            )
            d_inh = json.loads(p_inh.stdout)
            self.assertEqual(Path(d_inh["specs_dir"]).resolve(), (main_repo / ".agent" / "specs").resolve())
            self.assertEqual([s["path"] for s in d_inh["active_specs"]], ["main-only.md"])


if __name__ == "__main__":
    unittest.main()
