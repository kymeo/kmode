---
name: k-call
description: 手动呼叫外部顾问（异构模型）或隔离只读/写子代理并回读验收。
disable-model-invocation: true
---

# /k-call — 手动呼叫顾问与子代理

先读取 `~/.agents/kmode/core/worker.md` 与 `~/.agents/kmode/core/call-protocol.md`。

## 1. 明确目标与选人
- 梳理用户要派出去的独立任务（盲审、架构第二意见、长文档/大模块取证、样板苦力活）。
- 读 `~/.agents/kmode/local/advisors.json`（缺失回退 `defaults/advisors.json`），按当前宿主自动排除自派模型。

## 2. 出待派 TODO 清单确认
- 按 `call-protocol.md` 在正文输出整齐的 TODO 清单：写清**为何要派**、**具体任务**、**人类可读模型名**（如 `Claude Code Opus 5.5`、`Antigravity Gemini 4 Neon`、`Codex MiniMax M4`）、effort 选项与跳过项，并如实注明权限模式（默认只读；若需 `write` 必列文件白名单）。

## 3. 隔离派发与回读验收
- 将自包含任务书写入临时文件（含 `worker.md` 底线、客观原始材料、不含主控倾向、**严禁含生产真实行数据**）。
- 调用 `pwsh -File "$HOME\.agents\kmode\scripts\cast.ps1"`（显式传 `-CallerHost`）或本宿主干净子代理执行。
- 核对返回的 `git_unchanged` 与 `k_dir_unchanged`；亲手回读关键 `file:line` 核实后，在对话里清晰呈现结论、采纳判断与主观偏好待拍板项。
