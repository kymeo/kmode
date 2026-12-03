---
name: zengbh-mode
description: 仅在用户显式点名时使用。通用研发与分析总入口，按入参类型或定稿状态行自动按需读取对应子技能，不预载无关正文。
disable-model-invocation: true
argument-hint: <需求文档/链接> [拷问] | <定稿文件路径> [验收通过|已上线] | review | debug | data | retro | govern [all|docs|board]
---

# zengbh-mode 总入口（按需路由）

执行前，先定位当前项目的**项目档案** `.agent/zengbh-profile.md`（若存在则读取，不存在则用通用默认约定并在缺关键信息时直接问用户）：
1. 优先检查当前工作目录根下的 `.agent/zengbh-profile.md`；
2. 若当前目录在独立 git worktree 且不存在该文件，运行 `git rev-parse --path-format=absolute --git-common-dir` 取其上一级主仓目录，再读 `<主仓>/.agent/zengbh-profile.md`。

然后根据用户输入判断目标模块，**直接读取对应的子技能文件**（优先按相对路径 `../<模块>/SKILL.md`，若因符号链接层级导致相对路径不存在，则读 `~/.agents/zengbh-mode/skills/<模块>/SKILL.md`）并严格按该文件第一步执行（不要通过 Skill 工具二次调用，以免被手动触发开关拦下）：

- 参数是**需求文档、导出包、原型/任务链接**或明确要求出方案 → 读 [../plan/SKILL.md](../plan/SKILL.md)（带“拷问”时强制开拷问）
- 参数是**定稿文件路径** → 先读定稿第 1 行状态行（`状态：<状态> <日期>`）：
  - `方案已定稿` / `开发中` → 读 [../build/SKILL.md](../build/SKILL.md)
  - `待提测` → 读 [../test/SKILL.md](../test/SKILL.md)
  - `已提测` 且用户确认验收通过 → 读 [../release/SKILL.md](../release/SKILL.md)
  - `待上线` 且用户确认已上线 → 执行 [../release/SKILL.md](../release/SKILL.md) 第 4 节
  - 其余状态先向用户确认
- 参数涉及**代码审查 / 评审 / 挡上线核验** → 读 [../review/SKILL.md](../review/SKILL.md)
- 参数涉及**报错排查 / 线上异常 / 根因定位** → 读 [../debug/SKILL.md](../debug/SKILL.md)
- 参数涉及**数据分析 / 比例 / 留存 / 收入测算 / 汇报口径** → 读 [../data/SKILL.md](../data/SKILL.md)
- 参数涉及**复盘沉淀 / 整理规则 / 经验归档** → 读 [../retro/SKILL.md](../retro/SKILL.md)
- 参数涉及**工作区治理 / 清理老文档 / 文档体检 / 分支或 Worktree 看板 (`govern`)** → 读 [../govern/SKILL.md](../govern/SKILL.md)
- 意图不明确时，直接向用户确认要进入哪个模块。

> 状态行流转：`方案已定稿` → `开发中` → `待提测` → `已提测` → `待上线` → `已上线`（仅记在定稿第 1 行）。
