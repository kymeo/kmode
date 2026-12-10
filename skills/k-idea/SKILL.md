---
name: k-idea
description: 轻量聊想法与需求对齐，只读不落 plan.md，聊透后可手动转 k-plan。
disable-model-invocation: true
---

# /k-idea — 想法讨论与轻量对齐

先读取 `~/.agents/kmode/core/align.md`。全程只读不改源码、**绝不自动创建或修改 `plan.md`**（仅在术语拍板时原位更新 `.k/glossary.md`）。

## 1. 先查事实再发问
- 读项目规则、`.k/glossary.md`、相关 `.k/lore/` 与对应源码片段，能查清的事实直接核实不问人。
- 按 `align.md` 将未决点分流，只把人才能定的目标、口径、取舍与边界分轮在正文出题问清（每轮 1–3 题，上限 4 题，推荐置顶写清后果）。
- 若用户要求拉第二/三顾问一起看，读取 `~/.agents/kmode/core/call-protocol.md` 出待派 TODO 清单确认后派发。

## 2. 收尾
- 当前前沿清空后，在对话里给出紧凑结论块：**已拍板** / **已自定（供抽查）** / **跨角色待定** / **术语更新**。
- 明确告知：本轮未落盘 `plan.md`；若决定正式立项施工，请手动输入 `/k-plan`（或 `$k-plan`）。
