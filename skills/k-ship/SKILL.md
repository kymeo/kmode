---
name: k-ship
description: 正式发生产：git 补丁核对、对话输出人类版式上线清单并完结归档。
disable-model-invocation: true
---

# /k-ship — 发生产与归档

先读取 `.k/config.json` 与 `.k/active/<任务>/`（若多份活期任务先列清单让用户选）。

## 1. 补丁与提测前提核对
1. 在仓根跑 `pwsh -File "$HOME\.agents\kmode\scripts\diff.ps1" -ProjectRoot . -Fetch`（脚本不可用时手工执行 `git fetch`、`git cherry -v`、`git log --merges`、`git range-diff` 并注明降级）。
2. 核对 `.k/active/<任务>/test.md` 是否已有基于当前提交号的“可提测”结论；缺失或提交号过期时明确警示盲区。
3. 核查 `.k/active/<任务>/ops.log`：提醒用户是否尚有测试环境临时开关/造数需要还原。

## 2. 上线清单呈现（对话给人，文件给 AI）
- 参考 `.k/templates/` 下上线模板（无则用极简默认结构），在**对话窗口**按全局优雅版式直接输出完整可执行的上线清单：发布分支与提交范围、SQL 脚本（一条一块）、Nacos/定时任务配置项、灰度与发版后只读核验点、明确回滚步骤（绝不泄露明文生产密钥进 git）。
- 在 `.k/active/<任务>/ship.md`（≤ 40 行）仅记录供 AI 复盘与回滚的极简索引（提交号、变更项索引、回滚索引、发版后核验结果）。

## 3. 确认上线后归档
- 生产发版与发版后只读核验全部确认通过后（由用户确认），将 `.k/active/<任务>/` 整体移入 `.k/archive/YYYYMM-<任务>/`，保持 `.k/active/` 干净。
- 收尾提示：若本次有值得沉淀的坑，可运行 `/k-learn`。
