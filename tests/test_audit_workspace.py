"""audit_workspace.py 单元测试：私有层隔离/积压/超限体检、自定义目录、旧档案兼容与分支过滤。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KIT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = KIT_ROOT / "scripts"


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


class TestAuditWorkspace(unittest.TestCase):
    def test_private_layer_alerts_custom_specs_and_branch_filter(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "svc"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            (repo / "AGENTS.md").write_text("see [broken](docs/nope.md)\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            # 创建个人分支与同事分支
            _git(repo, "branch", "me/feat-a")
            _git(repo, "branch", "other/feat-b")

            # 故意不写 .git/info/exclude，使用旧档案名，塞超限 glossary 与 5 条 inbox
            agent_dir = repo / ".agent"
            agent_dir.mkdir()
            (agent_dir / "zengbh-profile.md").write_text(
                "- `base_branches`: `main`\n"
                "- `personal_prefix`: `me/`\n"
                "- `specs_dir`: `my_specs`\n",
                encoding="utf-8",
            )
            (agent_dir / "glossary.md").write_text("a" * 9000, encoding="utf-8")
            (agent_dir / "inbox.md").write_text(
                "\n".join(f"- [2026-12-06] [build] pit-{i} -> fix-{i}" for i in range(5)) + "\n",
                encoding="utf-8",
            )
            (repo / "my_specs").mkdir()
            (repo / "my_specs" / "s1.md").write_text("状态：已上线 2026-12-01\n# done\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "audit_workspace.py"), "--workspace", str(repo), "--json"],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            report = json.loads(proc.stdout)
            self.assertTrue(any("zengbh-profile.md" in w for w in report["warnings"]))

            pl = report["docs"]["private_layer"]
            self.assertFalse(pl["agent_excluded"])
            self.assertEqual(pl["inbox_pending"], 5)
            self.assertGreater(pl["glossary_bytes"], 8192)
            self.assertTrue(any("info/exclude" in n for n in pl["notes"]))
            self.assertTrue(any("积压 5 条" in n for n in pl["notes"]))

            # 死链检出 & 自定义 specs_dir 生效
            self.assertEqual(report["docs"]["L0_entry"][0]["dead_links"], ["docs/nope.md"])
            self.assertEqual(report["docs"]["L2_specs"][0]["status"], "已上线")

            # 分支看板仅显示 me/ 前缀，过滤掉 other/
            br_names = [b["branch"] for b in report["board"]["personal_branches"]]
            self.assertEqual(br_names, ["me/feat-a"])

    def test_skips_checklist_allows_gemini_md_and_empty_vs_merged_branches(self) -> None:
        """L2_specs 跳过上线清单；根目录 GEMINI.md 合法；空分支不误判为可安全删除，真实合入正常识别。"""
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "svc"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "README.md").write_text("hi\n", encoding="utf-8")
            (repo / "GEMINI.md").write_text("@AGENTS.md\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            # 1) 旧空分支：切出后无提交，后续 main 会推进
            _git(repo, "branch", "me/empty-old")

            # 2) --no-ff 真实合入分支
            _git(repo, "checkout", "-b", "me/merged-noff")
            (repo / "a.txt").write_text("a\n", encoding="utf-8")
            _git(repo, "add", "a.txt")
            _git(repo, "commit", "-m", "feat a")
            _git(repo, "checkout", "main")
            _git(repo, "merge", "--no-ff", "me/merged-noff", "-m", "merge feat a")

            # 3) cherry-pick 真实合入分支（先推进 main 使 cherry-pick 产生不同父提交/新 SHA）
            _git(repo, "checkout", "-b", "me/cherry-picked")
            (repo / "b.txt").write_text("b\n", encoding="utf-8")
            _git(repo, "add", "b.txt")
            _git(repo, "commit", "-m", "feat b")
            cp_sha = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True
            ).stdout.strip()
            _git(repo, "checkout", "main")
            (repo / "main_adv.txt").write_text("adv\n", encoding="utf-8")
            _git(repo, "add", "main_adv.txt")
            _git(repo, "commit", "-m", "advance main before cherry-pick")
            _git(repo, "cherry-pick", cp_sha)

            # 4) 刚从当前 main 切出的空分支（ahead=0, behind=0）
            _git(repo, "branch", "me/empty-fresh")

            # 5) 未合入 WIP 分支
            _git(repo, "checkout", "-b", "me/wip")
            (repo / "c.txt").write_text("c\n", encoding="utf-8")
            _git(repo, "add", "c.txt")
            _git(repo, "commit", "-m", "wip c")
            _git(repo, "checkout", "main")

            agent_dir = repo / ".agent"
            specs_dir = agent_dir / "specs"
            specs_dir.mkdir(parents=True)
            (agent_dir / "profile.md").write_text(
                "- `base_branches`: `main`\n- `personal_prefix`: `me/`\n", encoding="utf-8"
            )
            (specs_dir / "order.md").write_text("状态：待上线 2026-12-06\n# order\n", encoding="utf-8")
            (specs_dir / "order-上线清单.md").write_text("# order 上线清单\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "audit_workspace.py"), "--workspace", str(repo), "--json"],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            report = json.loads(proc.stdout)

            # GEMINI.md 不进 root_stray_docs
            stray_names = [x["path"] for x in report["docs"]["root_stray_docs"]]
            self.assertNotIn("GEMINI.md", stray_names)

            # L2_specs 跳过 *-上线清单.md
            spec_paths = [x["path"] for x in report["docs"]["L2_specs"]]
            self.assertEqual(spec_paths, [".agent/specs/order.md"])

            by_br = {b["branch"]: b for b in report["board"]["personal_branches"]}
            for empty_br in ("me/empty-fresh", "me/empty-old"):
                self.assertEqual(by_br[empty_br]["merged_into"], [], by_br[empty_br])
                self.assertEqual(by_br[empty_br]["empty_bases"], ["main"], by_br[empty_br])
                self.assertNotIn("可安全删除", by_br[empty_br]["suggestion"])
                self.assertIn("领先 0 个提交", by_br[empty_br]["suggestion"])

            for merged_br in ("me/merged-noff", "me/cherry-picked"):
                self.assertEqual(by_br[merged_br]["merged_into"], ["main"], by_br[merged_br])
                self.assertIn("可安全删除", by_br[merged_br]["suggestion"])

            self.assertEqual(by_br["me/wip"]["merged_into"], [])
            self.assertEqual(by_br["me/wip"]["empty_bases"], [])
            self.assertIn("未推送远端", by_br["me/wip"]["suggestion"])

    def test_scope_global_outside_git_detects_bleed_v1_duplicates_and_bad_link(self) -> None:
        """--scope global 可在非 Git 目录运行并返回 0，检出超限/越界全局文件、v1 旧副本、多副本与单子目录错链。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            non_git = root / "plain-dir"
            non_git.mkdir()
            fake_home = root / "home"
            fake_home.mkdir()

            # 1) 超 1600 B 且混入研发流程/脚本的 CLAUDE.md + 正常的 GEMINI.md
            claude_md = fake_home / ".claude" / "CLAUDE.md"
            claude_md.parent.mkdir(parents=True)
            claude_md.write_text(
                "结论先行。\n请运行 deploy.ps1 与 hook.sh，用 worktree 和 cherry-pick 配合 specs_dir、branch_strategy 再 git push。\n"
                + ("规" * 600) + "\n",
                encoding="utf-8",
            )
            gemini_md = fake_home / ".gemini" / "GEMINI.md"
            gemini_md.parent.mkdir(parents=True)
            gemini_md.write_text("# 风格\n结论先行，完整中文。\n", encoding="utf-8")

            # 2) v2 完整副本（.agents/zengbh-mode）
            v2_dir = fake_home / ".agents" / "zengbh-mode"
            (v2_dir / "scripts").mkdir(parents=True)
            (v2_dir / "scripts" / "zkit.py").write_text("# ok\n", encoding="utf-8")
            (v2_dir / "skills" / "zengbh-mode").mkdir(parents=True)
            (v2_dir / "skills" / "zengbh-mode" / "SKILL.md").write_text("---\nname: zengbh-mode\n---\n", encoding="utf-8")

            # 3) 独立物理 v1 旧副本（.gemini/config/plugins/zengbh-mode：缺 zkit.py 且残留 grill/retro）
            v1_dir = fake_home / ".gemini" / "config" / "plugins" / "zengbh-mode"
            (v1_dir / "skills" / "grill").mkdir(parents=True)
            (v1_dir / "skills" / "retro").mkdir(parents=True)

            # 4) 单子目录错链（.gemini/config/skills/zengbh-mode -> v2_dir/skills/zengbh-mode）
            bad_link = fake_home / ".gemini" / "config" / "skills" / "zengbh-mode"
            bad_link.parent.mkdir(parents=True)
            target_sub = v2_dir / "skills" / "zengbh-mode"
            try:
                os.symlink(target_sub, bad_link, target_is_directory=True)
            except OSError:
                # Windows 非管理员环境用 mklink /J 创建 NTFS Junction
                subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(bad_link), str(target_sub)],
                    check=True, capture_output=True, text=True,
                )

            try:
                proc = subprocess.run(
                    [
                        sys.executable, str(SCRIPTS_DIR / "audit_workspace.py"),
                        "--workspace", str(non_git), "--scope", "global", "--home", str(fake_home), "--json",
                    ],
                    capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertIsNone(report["repo"])
                self.assertNotIn("docs", report)
                self.assertNotIn("board", report)

                g = report["global"]
                sf_map = {x["slot"]: x for x in g["style_files"]}
                self.assertTrue(sf_map[".claude/CLAUDE.md"]["over_limit"])
                self.assertEqual(
                    set(sf_map[".claude/CLAUDE.md"]["bleed_hits"]),
                    {".ps1", ".sh", "worktree", "cherry-pick", "specs_dir", "branch_strategy", "git push"},
                )
                self.assertFalse(sf_map[".gemini/GEMINI.md"]["over_limit"])
                self.assertEqual(sf_map[".gemini/GEMINI.md"]["bleed_hits"], [])
                self.assertFalse(sf_map[".codex/AGENTS.md"]["exists"])

                self.assertTrue(g["duplicate_copies"])
                self.assertEqual(len(g["unique_copy_roots"]), 2)

                m_map = {m["slot"]: m for m in g["mounts"]}
                self.assertFalse(m_map[".agents/zengbh-mode"]["is_v1"])
                self.assertFalse(m_map[".agents/zengbh-mode"]["single_subdir_link"])
                self.assertTrue(m_map[".gemini/config/plugins/zengbh-mode"]["is_v1"])
                self.assertTrue(any("grill" in r for r in m_map[".gemini/config/plugins/zengbh-mode"]["v1_reasons"]))
                self.assertTrue(any("retro" in r for r in m_map[".gemini/config/plugins/zengbh-mode"]["v1_reasons"]))
                self.assertTrue(m_map[".gemini/config/skills/zengbh-mode"]["single_subdir_link"])

                # 同步验证 Markdown 输出可正常渲染且返回 0
                proc_md = subprocess.run(
                    [
                        sys.executable, str(SCRIPTS_DIR / "audit_workspace.py"),
                        "--workspace", str(non_git), "--scope", "global", "--home", str(fake_home),
                    ],
                    capture_output=True, text=True, encoding="utf-8",
                )
                self.assertEqual(proc_md.returncode, 0, proc_md.stderr)
                self.assertIn("全局层体检", proc_md.stdout)
                self.assertIn("单子目录错链", proc_md.stdout)
            finally:
                if os.path.lexists(bad_link):
                    try:
                        bad_link.unlink()
                    except OSError:
                        os.rmdir(bad_link)

    def test_worktree_splits_wip_and_scratch_files(self) -> None:
        """board 看板应区分已跟踪 wip_files 与未跟踪 scratch_files，并保留 dirty_files 总计。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo = root / "svc"
            repo.mkdir()
            _git(repo, "init", "-b", "main")
            _git(repo, "config", "user.email", "ci@example.com")
            _git(repo, "config", "user.name", "ci")
            (repo / "base.txt").write_text("v1\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "init")

            (repo / ".agent").mkdir()
            (repo / ".agent" / "profile.md").write_text(
                "- `base_branches`: `main`\n- `personal_prefix`: `me/`\n", encoding="utf-8"
            )

            # 1) 已合入分支，对应 worktree 仅含 2 个未跟踪草稿文件
            _git(repo, "checkout", "-b", "me/done-scratch")
            (repo / "done.txt").write_text("ok\n", encoding="utf-8")
            _git(repo, "add", "done.txt")
            _git(repo, "commit", "-m", "done feature")
            _git(repo, "checkout", "main")
            _git(repo, "merge", "--no-ff", "me/done-scratch", "-m", "merge done")

            wt_scratch = root / "wt-scratch"
            _git(repo, "worktree", "add", str(wt_scratch), "me/done-scratch")
            (wt_scratch / "tmp1.log").write_text("log\n", encoding="utf-8")
            (wt_scratch / "tmp2.sql").write_text("select 1;\n", encoding="utf-8")

            # 2) 进行中分支，对应 worktree 含 1 处已跟踪修改 + 1 个未跟踪文件
            wt_wip = root / "wt-wip"
            _git(repo, "worktree", "add", "-b", "me/active-wip", str(wt_wip), "main")
            (wt_wip / "base.txt").write_text("v2\n", encoding="utf-8")
            (wt_wip / "note.txt").write_text("scratch\n", encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "audit_workspace.py"), "--workspace", str(repo), "--scope", "board", "--json"],
                capture_output=True, text=True, check=True, encoding="utf-8",
            )
            report = json.loads(proc.stdout)
            by_br = {b["branch"]: b for b in report["board"]["personal_branches"]}

            s_br = by_br["me/done-scratch"]
            self.assertEqual(s_br["wip_files"], 0)
            self.assertEqual(s_br["scratch_files"], 2)
            self.assertEqual(s_br["dirty_files"], 2)
            self.assertIn("仅含 2 个未跟踪草稿", s_br["suggestion"])

            w_br = by_br["me/active-wip"]
            self.assertEqual(w_br["wip_files"], 1)
            self.assertEqual(w_br["scratch_files"], 1)
            self.assertEqual(w_br["dirty_files"], 2)
            self.assertIn("已跟踪未提交改动", w_br["suggestion"])


if __name__ == "__main__":
    unittest.main()
