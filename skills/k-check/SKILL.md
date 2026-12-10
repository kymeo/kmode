---
name: k-check
description: 实证审码：机械快扫自动定轻深审 + 实跑测试 + 隔离证伪审查。
disable-model-invocation: true
---

# /k-check — 实证审码

先读取 `~/.agents/kmode/core/redline.md` 与 `~/.agents/kmode/core/call-protocol.md`。只报真问题，每条挡上线项主控须亲手回读 `file:line` 核实。

## 1. 机械快扫与实跑测试（前置硬门禁）
1. 在仓根跑 `pwsh -File "$HOME\.agents\kmode\scripts\scan.ps1" -ProjectRoot .`（脚本不可用时按 `redline.md` 手工检查并在报告注明降级）。
2. 若 `.k/config.json` 配有 `quality_gate_cmd` 与 `test_cmd`，先实跑并如实记录结果（仅贴 inline diff 无仓库时标明未实跑）。

## 2. 客观分档（由 `scan.ps1` 自动判定）
- **轻审（`LIGHT`）**：生产代码 ≤ 80 行且 ≤ 4 文件，且 0 高危新增行、0 删弱测试、0 门禁/契约文件变更、`plan.md` 未标 `[高]` → 主控单路干净快审。
- **深审（`DEEP`）**：命中任一升级条件 → 按 `call-protocol.md` 合并输出 1 张待派 TODO 清单（双视角隔离审查：逻辑与红线 vs 契约与边界 + 异构第二顾问盲审），经用户一次拍板后派发。

## 3. 实证证伪与挡上线标准
- **挡上线 6 类**：算错钱/精度错、丢改数据/事务吞异常/锁错乱、越权/明文凭据日志/SQL 注入、漏关键边界或老端兼容、错误外部消息/重复回调副作用、发布事故（锁表 DDL/死循环/启动失败）。
- 本地可低成本复现的挡上线意见，**优先附可执行复现测试或探针命令证伪**，减少纯文字争论；所有发现经主控回读核实后，分“挡上线 / 建议 / 偏好待拍板”给出明确结论。
