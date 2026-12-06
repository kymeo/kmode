---
name: zengbh-mode
description: 仅用户显式点名时使用。总路由（10 技能，含可选 data），按入参或定稿状态加载单个子技能。
disable-model-invocation: true
argument-hint: <需求|定稿> | review | debug | data | meta | govern
---

# zengbh-mode 总入口

> `<KIT>` = 本 `SKILL.md` 上两级绝对路径（或 `${CLAUDE_PLUGIN_ROOT}`），禁在业务仓跑相对路径脚本。

1. 跑 `python <KIT>/scripts/zkit.py context --workspace <仓库>` 读档案与定稿；若未建 `.agent/profile.md`，先问是否跑 `zkit.py init`。
2. 直接读对应单个子技能执行：

| 入参或定稿状态 | 目标 |
| :--- | :--- |
| 需求/原型/出方案（带“拷问”深问） | [plan](../plan/SKILL.md) |
| 定稿 `方案已定稿` / `开发中` | [build](../build/SKILL.md) |
| 定稿 `待提测` | [test](../test/SKILL.md) |
| 定稿 `已提测`（已验收） | [release](../release/SKILL.md) |
| 定稿 `待上线`（已上线） | [release](../release/SKILL.md) §4 |
| 代码审查 / 挡上线 | [review](../review/SKILL.md) |
| 报错排查 / 根因定位 | [debug](../debug/SKILL.md) |
| 数据分析（可选技能） | [data](../data/SKILL.md) |
| 复盘与双出口沉淀 | [meta](../meta/SKILL.md) |
| 文档体检与分支看板 | [govern](../govern/SKILL.md) |

意图不明结合活期定稿给选项。流转：`方案已定稿→开发中→待提测→已提测→待上线→已上线`。
