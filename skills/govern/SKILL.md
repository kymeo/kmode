---
name: govern
description: 仅在用户显式点名时使用。工作区治理：四层文档闭环体检（清理陈年文档与死链、归档留底至 docs/archive/）与本机 Worktree/个人分支看板。
disable-model-invocation: true
argument-hint: [all | docs | board]
---

# 工作区治理（文档闭环 + 分支/Worktree 看板）

核心原则：**脚本只读采客观事实，AI 结合语义出拍板表，用户勾选确认后再执行任何移动、修改或删除。**

## 1. 四层文档生命周期标准

| 层级 | 路径 | 职责与索引规则 | 更新与归档闭环 |
| :--- | :--- | :--- | :--- |
| **L0 唯一入口** | `AGENTS.md`（`CLAUDE.md` 单行 `@AGENTS.md`） | 目录导航 + 按任务路由表 + 极少全局红线（控在 4–8 KB） | 仅模块/路由变动时更新 |
| **L1 常驻知识** | `.agent/context/*.md` + `.agent/zengbh-profile.md` | 长期有效事实（表口径、中间件、模块地图、规范）；**必须被 `AGENTS.md` 索引** | `release` 上线同步 + `retro` 先减后加 |
| **L2 活期任务** | `.agent/specs/*.md`、`docs/requirements/*`、`docs/analysis/*` | 单次需求定稿、导出包、专题分析（草稿放 `_drafts/`）；**不进 `AGENTS.md`** | 上线/结案后移入 `L3` 留底，草稿与冗余导出包清理 |
| **L3 历史归档** | `docs/archive/YYYY-MM/` | 已上线定稿、已结案分析报告留底（方便上线后排错回查）；不进索引 | 只留不常读，保持主目录清爽 |

> 改写 `AGENTS.md` 或 `.agent/context/` 时，遵循 [../agent-docs/SKILL.md](../agent-docs/SKILL.md) 的单源真理、上下文指针与精简原则。

## 2. 执行步骤

### 第 1 步：运行只读体检脚本

优先用本技能同目录 `scripts/audit_workspace.py`（符号链接环境下可用 `~/.agents/zengbh-mode/skills/govern/scripts/audit_workspace.py`）：

```powershell
python "<SKILL_DIR>/scripts/audit_workspace.py" --workspace "<仓库路径>" --scope <all|docs|board>
```

> 查看板且需要核对最新远端状态时，可加 `--fetch`。脚本会自动从 `.agent/zengbh-profile.md` 识别个人分支前缀（自动过滤同事分支）并跳过敏感凭据文件正文。

### 第 2 步：输出拍板清单（绝不私自执行破坏性操作）

根据脚本输出，按需定向阅读少量疑似过期或无归属文档的标题/摘要，交付一张**编号拍板表**：

1. **文档治理拍板表**（按动作分组）：
   - **建议归档留底（移入 `docs/archive/YYYY-MM/`）**：已上线定稿、已结案专题分析报告、根目录遗留的历史文档。
   - **高置信度建议删除**：`_drafts/` 过程草稿、已上线需求不再需要的导出包（`docs/requirements/`）、已彻底失效的临时提示词/流水账。
   - **建议更新/索引对齐**：`AGENTS.md` 死链、未被索引的 L1 孤儿文档、`CLAUDE.md` 未收敛为 `@AGENTS.md`、明显过胖需拆分的常驻文件。
2. **Worktree 与个人分支看板**（仅含本机 worktree 与个人分支）：
   - 按“**可安全回收 / 需你决定 / 进行中保留**”列出每条所在路径、未提交改动数、是否已合入基线、最近提交摘要与操作建议。
   - 提醒双轨规范：单线开发直写个人分支，并行/插单才开临时 worktree 且用完即删。

### 第 3 步：按用户勾选落地执行

等用户回复具体编号（例如“1、2 归档，3、4 删掉，分支 1 清理”）后再执行：
- 归档统一移动至 `<仓库>/docs/archive/YYYY-MM/`（自动建目录）；
- 删除带未合入提交的分支或含未提交改动的 worktree 前，再次明确向用户确认不可逆风险；
- 完成后复跑一次脚本或 `git worktree list` 验证结果干净。
