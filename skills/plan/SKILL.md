---
name: plan
description: 仅用户显式点名时使用。方案设计：查事实、阻塞过滤对齐、产定稿并按需出 HTML 评审页。
disable-model-invocation: true
argument-hint: <需求路径/链接> [拷问]
---

# 方案设计（Plan）

产出新会话拿到就能开工的定稿。只读代码、库和配置，只写 `docs_req_dir` 与 `specs_dir`。遵循 [alignment-protocol.md](../../references/alignment-protocol.md)。

## 1. 预载上下文与读需求
- 跑 `python <KIT>/scripts/zkit.py context`，按 `prd_source` 获取完整需求正文、截图与原型；同名定稿已存在则增量更新。
- 若 `advisor_cmd` 非空，在后台发起独立出方案（仅喂用户原话与原始资料）；留空跳过。
- 完成标准：逐条列出功能点、规则、开关及出处。

## 2. 查现状与高危底线
- 查清代码入口、库表字段、配置与老版本兼容；大范围搜索交只读子代理只收结论。
- 涉及核心模块重构按需读 [deep-module.md](../../references/deep-module.md)；命中 `mandatory_tdd_paths` 或资金/锁/状态机/幂等必读 [backend-hazards.md](../../references/backend-hazards.md)。
- 完成标准：每条需求都有“现状”与“要改什么”，零猜测。

## 3. 阻塞过滤与对齐
- 不卡主流程的外部待定（如待 `biz_owner` 确认的文案）按保守默认值推进，记入 `## 非阻塞待确认`；阻塞项分轮集中用大白话提问（附推荐项与可复制话术）。
- 带“拷问”或触及高危硬刹车项时，走完决策树前沿并获确认。

## 4. 落盘定稿与门禁
- 按 [spec-template.md](spec-template.md) 写入 `specs_dir`，首行写 `状态：方案已定稿 YYYY-MM-DD`，改动清单每条标 `[高]`/`[中]`/`[低]`。
- 若启用了第二顾问，合并其意见并标采纳/不采纳理由；业务分歧交用户拍板。
- 跑 `python <KIT>/scripts/zkit.py validate <定稿路径>` 必须通过（退出码 0）。
- 命中 `[高]` 风险、≥ 3 个模块或复杂状态流转时，按 [report-viewer.template.html](../../templates/report-viewer.template.html) 生成同名 `.html` 离线评审页。

## 5. 交接
汇报要点、非阻塞待确认项与路径；末尾附一行可复制的新会话承接提示词（`/zengbh-mode <定稿路径>` + 状态与下一步）。
