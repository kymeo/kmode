---
name: audit
description: 代码审查流程：盘点改动、机械快扫、定档、按两个审查视角（经 dispatch 隔离派发）与跨模型证伪审查，再回读核实、归类与给结论。当用户要求 review/审查/检查 diff、分支、PR 或改动质量时使用；即使 diff 已贴在对话里且看似很快就能看完也适用。仅写 commit 说明、解释代码或排查报错时不触发。
---

# audit — 代码审查

> 非 Claude Code 环境（Codex CLI / Antigravity CLI）下，本技能涉及的 Claude 专有工具与链接按仓库根目录 `ADAPTERS.md` 对应或降级；Claude Code 环境忽略本行。

**只报真问题，给足证据，主控必须亲手回读核实每条挡上线项。** 避开 Claude Code 内置 `/review` 与 `/code-review`，本技能统一用 `/audit`。

## 1. 固定基线与零脚本机械快扫

**若用户只贴了 inline diff（无仓库可跑命令）**：跳过本节命令，直接按第 2–7 节审查，并注明“未执行仓内静态检查”。

**在代码仓根目录执行**（必须同时覆盖未提交改动与未跟踪新文件；`git diff --name-only` 输出相对仓库根的路径，在子目录运行会静默漏报）：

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
   $pat = '\[DEBUG-[A-Za-z0-9_-]+\]|\$\{[^}\s]+\}|@SuppressWarnings\s*\(\s*"all"\s*\)|\bNOSONAR\b|CHECKSTYLE:OFF|@ts-ignore|@ts-nocheck|eslint-disable|nosemgrep|gitleaks:allow|#\s*nosec|pragma:\s*no cover|istanbul ignore|@Disabled\b|@Ignore\b|@pytest\.mark\.skip|\.(skip|todo)\(|\b(float|double|Float|Double)\s+\w*(amount|price|money|balance|fee|cost|yuan|cent)\w*|\b(password|passwd|api_key|secret_key|access_token|private_key)\s*[:=]\s*["''][^"''\s]{8,}["'']|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|sk_live_[0-9a-zA-Z]{16,}|whsec_[0-9a-zA-Z]{16,}|glpat-[0-9A-Za-z_-]{20}|@author\b|@date\b|(//|/\*|\*|#|--|<!--)\s*[\[(]?(TODO|FIXME|XXX)\b'
   git diff -U0 --no-color <base> | Select-String -Pattern '^\+(?!\+\+\s)' | Select-String -Pattern $pat
   # untracked 新文件不在 diff 里，整文件扫一遍
   git -c core.quotepath=false ls-files --others --exclude-standard | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | ForEach-Object { Select-String -LiteralPath $_ -Pattern $pat }
   ```
   *(同时检查 `git status --porcelain` 中被删除的测试文件 `D *Test*`/`*test*`、同一测试文件 `@Test` 删多加少，以及 `.agent/` 门禁配置是否被同 diff 修改弱化。命中 `@author`/`@date`/`TODO` 按主仓 `java-coding-standards.md` 判定；密钥类命中在测试代码里可降级为建议；`${...}` 只在 MyBatis XML/注解 SQL 里算注入风险，Spring `@Value`、YAML 与模板字符串命中忽略。)*
4. **跨行空 `catch` 快扫（零依赖，不依赖外部 `rg`）**：
   - 先用 `git -c core.quotepath=false diff --name-only <base>` 拿到改动源码文件列表，再并上 `git -c core.quotepath=false ls-files --others --exclude-standard` 的未跟踪新文件。
   - 对这些文件调用 Claude Code 内置 **`Grep` 工具**，开启 `multiline: true`，模式 `catch\s*\([^)]*\)\s*\{\s*\}`（Python 用 `except[^:\n]*:\s*\n\s*pass\b`）。
   - 命中的行对照 diff 确认为本次新增后报告；`catch` 里仅打日志/仅注释等语义吞异常留给下一步审查。
5. **换行符翻转快扫**（整文件 CRLF/LF 翻转会让每行都变成改动；2026-12-08 实测可用）：
   ```powershell
   git -c core.quotepath=false diff --name-only --diff-filter=M <base> | ForEach-Object {
     $a = @((git diff --numstat <base> -- $_) -split '\s+')
     $b = @((git diff --numstat --ignore-cr-at-eol <base> -- $_) -split '\s+')
     if ($a[0] -eq '-') { return }  # 二进制文件 numstat 输出 '-'，跳过
     $na = [int]$a[0]; $nb = if ($b[0]) { [int]$b[0] } else { 0 }
     if ($na -gt $nb) { "换行符变化: $_ (新增行 $na，忽略行尾 CR 后 $nb)" }
   }
   ```
   *(BOM 与编码不做机械检查：看 diff 时首行出现不可见字符改动、或中文成片乱码（GBK 老文件被存成 UTF-8），按发布事故类报出。)*

## 2. 判定审查档位

- **轻量快审**：低风险小改（无定稿或仅文案/DTO/简单查询，无高危信号）→ 主控直接快查 + 结论。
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

## 4. 两个审查视角（深度审查）

为防止“代码写得很干净”掩盖“需求做偏”，深度审查分两个视角。**调用 `dispatch` 以“并行分栏”派发**（每个视角一个独立审查者，按其角色表选执行者与档位），汇总时**分栏呈现、不合并重排**。下面是给两个审查者的任务说明要点：

- **视角 A — 反例与规范**（材料里**不给定稿**，避免被需求叙述带偏）：
  - 对照 `redline` 的 7 类硬防线与防松动底线 + 仓库 `java-coding-standards.md` / `CODING_STANDARDS.md`。
  - **不只看 diff**：对本次重命名、改签名、改字段/枚举或删逻辑的符号，检查**未被修改但可能崩溃的外部调用方文件**。
  - 顺带指出可删除的冗余代码与明显坏味道（仅作“建议”，不冒充挡上线）。
- **视角 B — 定稿忠实度**（无定稿则跳过并注明）：
  - 逐条对照 `.agent/specs/<任务>.md`，报告：(a) 漏做或残缺的需求；(b) 未要求的越界改动；(c) 看似实现但与规则不符之处，每条引用定稿原文。

## 5. 跨模型证伪（深度审查）

再经 `dispatch` 派一个**外部模型**做对抗式找错（命中资金/并发/锁/DDL 等高危时必做），**最多 2 轮**。材料只给 diff 范围、定稿路径、高危文件清单与本技能、`redline` 的路径，要求对抗式找错、不总结不客套；**不给主控结论与“为什么我觉得安全”的推理**。外部模型不可用而降级时，报告注明“本次未经跨模型证伪”。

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

- [ ] 已覆盖未提交改动与 untracked 文件，完成仓内脚本、单行快扫、跨行空 `catch` 与换行符翻转扫描。
- [ ] 深度审查分栏输出 `## 视角 A：反例与规范` 与 `## 视角 B：定稿忠实度`（不重排）。
- [ ] 每条挡上线项 4 项证据齐全，已亲手回读核实并按 4 级归类。
- [ ] 末尾给出明确结论：**通过 / 挡上线（待修项列表） / 触发熔断待裁决**。
