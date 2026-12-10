---
name: k-save
description: 跨会话接力存档与恢复，写入 AI 极简 handoff.md。
disable-model-invocation: true
---

# /k-save — 跨会话交接

## 1. 存档（默认）
- 目标路径：有活期任务目录时写 `.k/active/<任务>/handoff.md`；无活期任务时写 `.k/handoff.md`；不在项目仓内时兜底写 `%TEMP%\kmode\handoff-latest.md`。
- 严格控在 **≤ 30 行 AI 极简信号**（零散文），只含 5 项：
  1. `阶段与目标`（含对应 `plan.md` 路径与当前分支/提交号）
  2. `已改文件与状态`（基于 `git status --short`，不靠回忆）
  3. `验证现状`（最近实跑命令与通过/失败结论，含 `ops.log` 未清测试遗产提示）
  4. `未决点与阻塞`
  5. `下一窗首条动作`（唯一明确起手动作）
- 写入后在对话里只用 2 行回复路径与起手恢复指令。

## 2. 续接（`/k-save resume`）
- 按顺序查找 `.k/active/*/handoff.md` → `.k/handoff.md` → `%TEMP%\kmode\handoff-latest.md`（多份列编号让用户选）。
- 读取后核对当前 `git status --short` 与分支是否漂移，用 3 行确认现状与首条动作后直接继续。
