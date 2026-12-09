---
name: handoff
description: 把当前会话压缩成轻量交接单写入系统 %TEMP%，方便换新窗口、切任务或交给 Codex 继续。仅手动触发。
disable-model-invocation: true
argument-hint: "[下一会话目标 | resume 接续最新交接单]"
---

# handoff — 跨会话交接单（支持一键开新会话与 resume）

> 非 Claude Code 环境（Codex CLI / Antigravity CLI）下，本技能涉及的 Claude 专有工具与链接按仓库根目录 `ADAPTERS.md` 对应或降级；Claude Code 环境忽略本行。

在阶段边界（如聊完方案、改完一半被插单、窗口过长、准备切到另一个工具/窗口）生成一份**可移植、防漂移**的交接 Markdown；**也支持在新窗口敲 `/handoff resume` 免复制路径自动续接**。

## 0. 续接模式（`/handoff resume`）

当入参为 `resume`（或用户说“接着上次交接继续”）时：
1. 优先读取 `%TEMP%\handoff-latest-<当前目录名>.md`；若不存在，扫描 `%TEMP%\handoff-*.md` 取最新修改的一份（若有多份近期不同任务，列前 3 份让用户点选）。
2. 先按顶部提醒执行 `git status --short`、`git branch --show-current`、`git log -3 --oneline` 核实真实状态是否已漂移。
3. 汇报“已接续 `<标题>`（生成于 `<时间>`）+ 状态有无漂移 + 建议第一步”，直接推进。

> **先判断是否真需要写交接**（按成本从低到高）：
> `1. 能继续就继续（保留一手上下文）` → `2. 后续与本会话无关直接 /clear` → `3. 跨窗口/跨工具/切目录/插单分支用 /handoff` → `4. 独立可离线任务派子代理` → `5. 最后才选 /compact`

## 1. 输出路径（时间戳归档 + `latest` 指针）

写入 **系统临时目录 `%TEMP%`**（Windows 下通过 `$env:TEMP`，绝不污染业务仓目录）：
- 归档副本：`handoff-<简短英文slug>-<YYYYMMDD-HHMM>.md`（例：`%TEMP%\handoff-order-refund-20261208-1430.md`）
- **同步覆盖最新指针**：`handoff-latest-<当前目录名>.md`（供新窗口 `/handoff resume` 零复制读取）

## 2. 编写原则

- **顶部必带时间戳与漂移声明**：明确告知接手 Agent“以下状态仅在生成时刻成立，分支、commit、未提交改动与外部环境可能已变化，动手前必须先核实”。
- **只引路径，不抄全文**：定稿（`.agent/specs/*.md`）、`solutions/`、commit SHA、diff 文件**全部引用绝对路径或编号**，绝不把定稿或长代码粘贴重复一遍。
- **聚焦下一步**：若用户传入了参数（如“继续提测”），全文围绕该目标裁剪，无关死胡同用 1 行带过（只写已排除的坑，免得下一窗口重踩）。
- **控制篇幅**：目标 **30–60 行**，接手 Agent 一眼看完。
- **凭据安全**：`%TEMP%` 交接单不写明文密码、Token、API Key 或私钥（只写凭据索引路径或环境变量名）。

## 3. 交接单模板

```markdown
# Handoff: <任务标题>

- **生成时间**：YYYY-MM-DD HH:MM (Asia/Shanghai)
- **工作目录**：`<绝对路径>`
- **分支 / HEAD**：`<branch>` @ `<short_sha>`（`<干净 / 有未提交改动>`）
- **⚠️ 状态漂移提醒**：本文所有事实仅在生成时刻核实；分支、提交、工作区、测试库与 Nacos 状态可能已变动，**执行任何修改前请先用 `git status` / `git log -3` 与只读查询重新核实**。

## 目标与当前进度
- **目标**：<1–2 句>
- **已完成**：<条目 + commit SHA 或定稿已勾选编号>
- **未完成 / 阻塞点**：<条目 + 卡点原因>

## 关键决策与已排除的坑
- <定稿之外、对话里刚拍板的关键决定（附原因）>
- <已试过且证明行不通的路径，避免重复踩坑>

## 参考产物（只引路径）
- 定稿：`<绝对路径>`
- 关键源码：`<path:line>`
- 相关案例 / 文档：`<绝对路径或 URL>`

## 下一步建议
1. <第一件事（带具体核实命令）>
2. <后续动作>
- **建议调用的技能**：`/build` / `/audit` / `/deliver` / `diagnose`（仅列实际需要的）
```

## 4. 完成条件

- [ ] 先实测 `git branch --show-current`、`git rev-parse --short HEAD`、`git status --short` 填写真实状态（非代码仓跳过）。
- [ ] 文件已写入 `%TEMP%`（含 `handoff-latest-<当前目录名>.md` 同步副本）且不含明文凭据。
- [ ] **主动确认一键开新会话（免复制粘贴）**：报告交接单路径，并询问——“要我直接新开一个干净的 **Claude Desktop** 会话并预填 `/handoff resume` 吗？（仅预填，按回车即跑）”。
  - 用户确认后执行：
    ```powershell
    $q = [Uri]::EscapeDataString('/handoff resume')
    $folder = [Uri]::EscapeDataString((Get-Location).Path)
    Start-Process "claude://code/new?q=$q&folder=$folder"
    # 纯终端 CLI 环境改为：claude-cli://open?cwd=$folder&q=$q
    ```
