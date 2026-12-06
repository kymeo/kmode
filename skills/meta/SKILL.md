---
name: meta
description: 仅用户显式点名时使用。双出口复盘沉淀：消费 inbox.md，优先转测试/Lint，其次写 glossary。
disable-model-invocation: true
argument-hint: [定稿路径或主题]
---

# 双出口复盘沉淀（Meta）

绝不私自修改规则、文档或门禁；所有沉淀项必须先出编号拍板表，经用户勾选后落盘。

## 1. 收集事实
跑 `python <KIT>/scripts/zkit.py context` 拉取 `.agent/inbox.md` 待转正条目，结合提交与定稿 `## Deltas`，只提取**真实返工、踩坑、口径误判或隐性规则**，剔除空泛大道理。

## 2. 双出口分流（代码门禁 > 自然语言）
每条先评估能否走出口 1，拦不住才走出口 2：

| 出口 | 适用类型 | 落点（上下文税） |
| :--- | :--- | :--- |
| **1. 门禁（优先）** | 重复技术坑、分层违规、边界/并发、安全模式 | 单测 / Lint / ArchUnit / `quality_gate_cmd` / `review_preflight.py`（**0 B**） |
| **2. 文档（兜底）** | 代码拦不住的隐性业务口径、术语映射、团队偏好 | `.agent/glossary.md` 或 `.agent/profile.md`（控预算） |

## 3. 先减后加
写入 `.agent/glossary.md` 前先查过时、重复或已被门禁覆盖的旧条目，优先“删旧换新”（单文件 ≤ 8 KB）。跨项目通用流程改进单列提示合入 `zengbh-mode`。

## 4. 拍板与清箱
用 ≤ 5 条表格列明：`编号 | 事实 | 出口 | 目标文件 | 精确改动（含删旧）`。复杂复盘可按需用 [report-viewer.template.html](../../templates/report-viewer.template.html) 出 HTML。确认落盘后清空 `.agent/inbox.md` 已处理条目。
