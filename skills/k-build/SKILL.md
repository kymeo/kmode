---
name: k-build
description: 红绿垂直切片施工：读 plan.md 或小需求，内建 TDD、高危防线与变卦台账。
disable-model-invocation: true
---

# /k-build — 红绿施工

先读取 `~/.agents/kmode/core/tactics.md`；改动涉及 7 类高危域时同时读取 `~/.agents/kmode/core/redline.md`。

## 1. 定位上下文
- 读项目规则、`.k/config.json`（取 `unit_test_cmd` / `test_cmd` / `base_branch`）、`.k/glossary.md` 与相关 `.k/lore/`。
- 若未指定任务，扫描 `.k/active/*/plan.md`：1 份直接读取，多份列清单请用户选，无活期则按用户一句话小需求施工（先 2 行亮清目标与最小改动面）。

## 2. 垂直切片施工纪律
- 严格按 `tactics.md` 垂直切片红绿推进：先见红测，再写最小实现过绿；优先跑 `unit_test_cmd` 精确单测，避免每轮全容器慢启动。
- 改公共接口/表/共享配置前先做爆炸半径检查；基于同一前提连续 2 次失败强制停下测前提本身。
- 严守 `redline.md` 禁走捷径变绿红线。
- 施工中若动了测试环境数据或配置，顺手追加一行到 `.k/active/<任务>/ops.log`。
- **中途需求或口径变更**：立即触发 `tactics.md` 第 5 节（先列前后对照 + 按 `ops.log` 与 `git status` 盘清并清零 5 类老需求遗产 + 原位刷新 `plan.md` 唯一真相，再切新需求）。

## 3. 完工收尾
- 跑通完整目标测试命令并亲眼看到通过输出（含回归测试，不止编译通过）。
- 收尾精炼列出改动、实跑验证输出与盲区；**只提示不强跳**：“测试已绿，要进 `/k-check` 本地审码，还是先 `/k-save` 存档？”
