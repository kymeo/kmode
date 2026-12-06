---
name: release
description: 仅用户显式点名时使用。上线发布：合入需求分支、分拣提交、出上线清单与线上只读验收。
disable-model-invocation: true
argument-hint: <定稿路径> [验收通过|已上线]
---

# 上线发布（Release）

先跑 `python <KIT>/scripts/zkit.py context` 并读定稿。若首行为 `待上线` 且已上线，直跳第 4 节。

## 1. 合入需求分支
按 `shared_merge_rule`（必要时在 `merge_worktree_dir` 隔离执行）合入需求分支；推送共享分支前先确认源与目标分支。

## 2. 补丁一致性与分拣提交
跑 `python <KIT>/scripts/zkit.py parity --base <基线> --source <个人> --target <需求> --test <测试>`，用 `patch-id` 核对验收补丁无遗漏/冲突改写，并分拣“本需求的”与“他人的”提交告知用户。

## 3. 生成上线清单
- 先经 `prod_readonly_env` 只读核对生产库表、配置与任务；已存在项标“已核对”。
- 按 [checklist-template.md](checklist-template.md) 写 `<定稿名>-上线清单.md`，只写待执行与待核对项。
- 跑 `python <KIT>/scripts/zkit.py validate <清单路径> --type checklist` 必须通过（退出码 0）。
- 定稿首行改为 `状态：待上线 YYYY-MM-DD`，汇报要点。

## 4. 线上只读验收与收尾
用户确认已上线后，按清单第 3 节只读核查接口、数据与日志并汇报结果。正常后：
1. 定稿首行改为 `状态：已上线 YYYY-MM-DD`；
2. 按 `## Deltas` 清理测试环境临时数据/配置，并询问是否归档至 `archive_dir/YYYY-MM/`；
3. 提示运行 [../meta/SKILL.md](../meta/SKILL.md) 做双出口沉淀。
