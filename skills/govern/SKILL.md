---
name: govern
description: 仅用户显式点名时使用。全局与工作区治理：风格瘦身、挂载巡检、文档体检与分支看板。
disable-model-invocation: true
argument-hint: [all | global | docs | board]
---

# 工作区治理（Govern）

原则：**脚本只读采事实，AI 出编号拍板表，用户勾选后再执行改动。**

## 1. 分层标准
- **全局层**（`.claude/CLAUDE.md`、`.gemini/GEMINI.md`、`.codex/AGENTS.md`）：仅说话与排版（≤1.6 KB）。
- **私有层**（`.agent/{profile,glossary,inbox}.md`）：配置、口径（≤8 KB）、纠偏；`info/exclude` 隔离。
- **L0 / L1**：`AGENTS.md`（≤8 KB，`CLAUDE.md` 单行 `@AGENTS.md`）索引 `.agent/context/*.md`。
- **L2 / L3**：活期 `specs_dir`、`docs_req_dir`、`docs/analysis/*` 结案迁 `archive_dir/YYYY-MM/`。

## 2. 执行步骤
1. **只读巡检**（`--scope global` 无需 Git 仓；`board` 按 `personal_prefix` 过滤同事分支）：
   ```powershell
   python <KIT>/scripts/audit_workspace.py --workspace <仓库路径> --scope <all|global|docs|board> [--fetch]
   ```
2. **输出编号拍板表**（绝不私自改动）：
   - **全局层**：读检出文件，对照 [global-style.example.md](../../templates/global-style.example.md) 拆三类供勾选：① **保留/重写**（仅说话与排版）；② **剥离迁移**（私有命令/分支策略迁至 `.agent/profile.md`，未建档先跑 `zkit.py init`）；③ **清理旧副本/错链**（多副本、v1 与单子目录错链）。
   - **私有层与文档**：隔离缺失、旧档案迁移、`glossary.md` 超限、`inbox.md` 积压、归档/删草稿、死链与孤儿 L1。
   - **分支看板**：脏改动与相对 `base_branches` 合入态（空分支不判可删）。
3. **备份后落地**：覆写或删改任何全局配置文件前，**必须先在同目录生成 `<原文件名>.bak.YYYYMMDD-HHMMSS` 备份**；删未合入分支或脏 worktree 前二次确认；完成后复跑脚本核验。
