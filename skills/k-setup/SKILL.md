---
name: k-setup
description: 项目建场：探测技术栈与环境坐标，按对齐协议配置人机分工与私有边界。
disable-model-invocation: true
---

# /k-setup — 项目建场与协作对齐

先读取 `~/.agents/kmode/core/align.md`，全程按共享对齐协议推进。本技能只管**当前项目侧**（本机硬链接与三宿主挂载由 `install.ps1 -Check` 检查，旧 `.agent/` 迁 `.k/` 由一次性脚本 `scripts/migrate-agent-to-k.ps1` 完成）。

## 1. 先查事实
- 探测仓库类型（团队多人仓 vs 个人仓）、主分支、技术栈、现有测试与单测选择命令、根目录规则文件（`AGENTS.md`/`CLAUDE.md`/`GEMINI.md` 是否受 git 跟踪）以及是否残留 `.agent/`。
- 若存在旧 `.agent/`，提醒用户先跑 `pwsh -File "$HOME\.agents\kmode\scripts\migrate-agent-to-k.ps1" -ProjectRoot .` 完成一次性备份与干净迁移（零共存）。

## 2. 对齐项目习惯（正文选择题，默认置顶）
用 1–2 轮简短选择题确认写入 `.k/config.json` 的个人与项目边界：
1. **上传与私有边界**：团队仓默认将 `/.k/` 与私有规则入口写入本机 `.git/info/exclude`（不碰团队 `.gitignore` 与受跟踪规则文件）；个人仓询问哪些共享入库。
2. **人机三档分工**：确认自主档 / 确认档 / 仅人类档（含 `/k-test` 是否由 AI 询问后代触测试构建），以及子代理/顾问确认粒度（`subagent_confirm`：`all` 或 `heavy_only`）。
3. **测试与环境坐标**：确认 `unit_test_cmd`（防 Spring Boot 全量启动慢）及项目对应的 GitLab / Jenkins / Nacos / DBX / Loki / XXL-JOB 标识。

## 3. 落盘与核验
- 基于 `~/.agents/kmode/defaults/config.schema.json` 生成或更新 `.k/config.json` 与 `.k/glossary.md` 骨架。
- 项目根目录只建 1 份 ≤ 25 行的极薄单真源规则入口（仅放指向 `.k/config.json`、`.k/glossary.md` 与仓内隐性坑的指针，不抄目录树）；若团队仓已跟踪 `AGENTS.md`，绝不修改它，仅在 `.git/info/exclude` 维护私有补充入口。
- 完成后运行 `git status --short` 确认本地工作流与 `.k/` 未进入团队仓待提交区。
