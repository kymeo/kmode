---
name: build
description: 仅用户显式点名时使用。编码阶段：对齐分支、按需 TDD、跑测与门禁自查、推送个人分支。
disable-model-invocation: true
argument-hint: <定稿文件路径>
---

# 编码实现（Build）

定稿是唯一依据。先跑 `python <KIT>/scripts/zkit.py context` 并读定稿，首行改为 `状态：开发中 YYYY-MM-DD`。遵循 [alignment-protocol.md](../../references/alignment-protocol.md)。

## 1. 对齐并切换分支
- 动手前对齐基线、个人、需求、测试四个分支并写入定稿 `branches` 行。
- 按 `branch_strategy`（结合 `base_branches`、`personal_prefix`）建分支：
  - `feature-per-task`（默认）：从 `origin/<基线>` 开独立特性分支。
  - `window-integration`：按生产基线 1 对 1 复用当期个人集成分支；仅新窗口或独立 hotfix 才另开。
- 单线默认在主工作区同步基线；仅并行插单时在 `merge_worktree_dir` 开临时 worktree，用完即删。

## 2. 实现改动清单
- 逐条实现改动清单、SQL 与配置。命中 `mandatory_tdd_paths` 时先读 [tdd-loop.md](../../references/tdd-loop.md)，垂直切片先红后绿。
- 若 `worker_cmd` 非空且任务边界清晰，可派发执行：显式附定稿与命中 `references/` 绝对路径、禁擅自加门禁或弹窗，返工默认开新会话；交回后主控必读 diff 并重跑单测。
- 发现定稿与现状不符时硬刹车告知用户，确认后追加到 `## Deltas` 再继续。

## 3. 测试与静态门禁
- 补齐测试清单测例，运行 `test_cmd` 全部通过并展示命令与输出。
- 若 `quality_gate_cmd` 非空，运行并清零报错。

## 4. 自查与审码
- 精简本次 diff（保持行为不变）；读 [../review/SKILL.md](../review/SKILL.md) 跑 `review_preflight.py` 分档审码并清零挡上线问题，有改动须回到第 3 步重跑。
- 复跑 `python <KIT>/scripts/zkit.py validate <定稿路径>` 确认通过。

## 5. 提交推送
按规范提交并推送个人分支（禁擅推共享分支），首行改 `状态：待提测 YYYY-MM-DD`，末尾附可复制新会话提示词（`/zengbh-mode <定稿路径>` + 下一步）。
