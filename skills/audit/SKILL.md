---
name: audit
description: 双轴隔离代码审查与跨模型回读证伪。当用户要求 review/审查/检查 diff、分支、PR 或改动质量时使用；即使 diff 已贴在对话里且看似很快就能看完也适用。仅写 commit 说明、解释代码或排查报错时不触发。
---

# audit — 双轴隔离审码与 Gemini 证伪

**只报真问题，给足证据，主控必须亲手回读核实每条挡上线项。** 避开 Claude Code 内置 `/review` 与 `/code-review`，本技能统一用 `/audit`。

## 1. 固定基线与零脚本机械快扫

**若用户只贴了 inline diff（无仓库可跑命令）**：跳过本节命令，直接按第 2–4 节审查，并注明“未执行仓内静态检查”。

**在代码仓内执行**（必须同时覆盖未提交改动与未跟踪新文件）：

1. **盘点全量改动**（`git diff base...HEAD` 会漏未提交和 untracked 文件）：
   ```powershell
   git status --porcelain
   git diff --stat <base>
   ```
   *(若 `.agent/config.json` 有 `base` 则用其值；也可对比用户指定 ref。)*
2. **跑仓内专属脚本**：若 `.agent/config.json` 配置了 `quality_gate_cmd` 或存在 `.agent/scripts/quality-gate.py`，先执行它并如实记录输出。
3. **单行底线快扫（UTF-8，防中文乱码）**：
   ```powershell
   [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
   $pat = '\[DEBUG-[A-Za-z0-9_-]+\]|\$\{[^}\s]+\}|@SuppressWarnings\s*\(\s*"all"\s*\)|\bNOSONAR\b|CHECKSTYLE:OFF|@ts-ignore|@ts-nocheck|eslint-disable|nosemgrep|gitleaks:allow|#\s*nosec|pragma:\s*no cover|istanbul ignore|@Disabled\b|@Ignore\b|@pytest\.mark\.skip|\.(skip|todo)\(|\b(float|double|Float|Double)\s+\w*(amount|price|money|balance|fee|cost|yuan|cent)\w*|\b(password|passwd|api_key|secret_key|access_token|private_key)\s*[:=]\s*["''][^"''\s]{8,}["'']'
   git diff -U0 --no-color <base> | Select-String -Pattern '^\+(?!\+\+\s)' | Select-String -Pattern $pat
   ```
   *(同时检查 `git status --porcelain` 中的 `??` 新文件、被删除的测试文件 `D *Test*`/`*test*`，以及 `.agent/` 门禁配置是否被同 diff 修改弱化。)*
4. **跨行空 `catch` 快扫（零依赖，不依赖外部 `rg`）**：
   - 先用 `git diff --name-only <base>` 拿到改动源码文件列表。
   - 对这些文件调用 Claude Code 内置 **`Grep` 工具**，开启 `multiline: true`，模式 `catch\s*\([^)]*\)\s*\{\s*\}`（Python 用 `except[^:\n]*:\s*\n\s*pass\b`）。
   - 命中的行对照 diff 确认为本次新增后报告；`catch` 里仅打日志/仅注释等语义吞异常留给下一步审查。

## 2. 判定审查档位

- **轻量快审**：低风险小改（无定稿或仅文案/DTO/简单查询，无高危信号）→ 主控单轴速查 + 结论。
- **深度审查**（命中任一即触发）：
  - 改动涉及 `redline` 的 7 类高危域（资金/积分、锁、幂等、事务、状态机、鉴权、DDL、对账）；
  - 删/改已有测试断言或改动 `.agent/` 门禁脚本；
  - 改动文件较多或定稿标 `[高]`。

## 3. 挡上线 6 类标准

1. 算错钱、金额精度或计费错误；
2. 丢/误改数据、事务吞异常或并发锁错乱；
3. 越权、敏感信息明文进日志（含 DTO `toString`）或 SQL 注入；
4. 漏定稿关键边界、老版本兼容或未确认越界；
5. 发错外部消息、错误异步任务或重复回调副作用；
6. 发布事故（启动失败、缺依赖、锁表 DDL、死循环、资源耗尽）。

## 4. 双轴隔离审查（深度审查）

为防止“代码写得很干净”掩盖“需求做偏”，用**两个独立只读上下文**并行审查，汇总时**分栏呈现、不合并重排**：

- **轴 A — 反例与规范轴**（不看定稿，避免被需求叙述带偏）：
  - 调用 `redline` 技能对照 7 类硬防线与防松动底线 + 仓库 `java-coding-standards.md` / `CODING_STANDARDS.md`。
  - **不只看 diff**：对本次重命名、改签名、改字段/枚举或删逻辑的符号，检查**未被修改但可能崩溃的外部调用方文件**。
  - 顺带指出可删除的冗余代码与明显坏味道（仅作“建议”，不冒充挡上线）。
- **轴 B — 定稿忠实度轴**（无定稿则跳过并注明）：
  - 逐条对照 `.agent/specs/<任务>.md`，报告：(a) 漏做或残缺的需求；(b) 未要求的越界改动；(c) 看似实现但与规则不符之处，每条引用定稿原文。

## 5. 第二顾问交叉审查（深度审查）

调用 **`dispatch`** 技能（`readonly` 模式）后台发起外部独立模型交叉审查（模型无关，默认 `medium`，高危资金/并发/锁/DDL 建议 `high`；用户也可指定模型/强度），**最多 2 轮**：

- **严禁喂入主控结论与推理**（“为什么我觉得安全”）：**只喂** diff 范围、定稿路径（契约）、高危文件清单，以及 `~/.agents/kmode/skills/audit/SKILL.md` 与 `redline/SKILL.md` 路径，提示词明确要求对抗式找错（不总结、不客套）。
- 若无可用外部 CLI 或触发降级，新开只读子代理交叉审查，并在报告注明“本次未经外部顾问交叉”。

## 6. 4 项证据、回读证伪与熔断

- **每条挡上线必须给齐 4 项证据**：`file:line`、可达调用路径、触发输入、后果与修复方向（注明停在静态回读还是运行实证）；说不清路径降级为“建议”。无问题明写：**“无挡上线问题”**。
- **亲手回读证伪**：顾问或子代理返回的每条挡上线，主控必须亲手回读 `file:line` 核实；高危分歧能低成本跑测时优先用单测跑红证伪。
- **4 级归类（按第一匹配优先级）**：
  1. **`契约不清`**：因定稿/上下文没写清导致的误报 → **先补清定稿**，不当普通噪音丢弃；
  2. **`有效需改`**：真问题 → 修代码并重跑受影响测试；
  3. **`有效权衡`**：真问题但修复收益低于成本 → 明文记录交给用户知情；
  4. **`噪音`**：顾问缺上下文导致的误判 → 过滤并写清理由。
- **`质疑表演` 熔断**：若连续 **2 轮**审查顾问都提出实质问题，主控却 **0 条**归类为 `有效需改`，说明可能陷入自我辩护——**立即停手，把原始发现与你的反驳一并交给用户裁决**。
- 写“无影响 / 无调用方 / 无此配置”须写明检索范围（分支/目录/库/配置空间）。

## 7. 完成条件

- [ ] 已覆盖未提交改动与 untracked 文件，完成仓内脚本、单行快扫与跨行空 `catch` 扫描。
- [ ] 深度审查分栏输出 `## 轴 A：反例与规范` 与 `## 轴 B：定稿忠实度`（不重排）。
- [ ] 每条挡上线项 4 项证据齐全，已亲手回读核实并按 4 级归类。
- [ ] 末尾给出明确结论：**通过 / 挡上线（待修项列表） / 触发熔断待裁决**。
