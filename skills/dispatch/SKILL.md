---
name: dispatch
description: 模型无关的外部模型调度（支持 Gemini / GPT / MiniMax / OpenCode 等 CLI，可指定模型、思考强度与只读/可写模式）。当需要叫外部旗舰模型做独立方案/交叉审码，或派 GPT/性价比模型写代码、补单测、改样板文件，或由 /spec 与 audit 自动调用时使用。
argument-hint: "[provider/model] [low|medium|high|xhigh] [readonly|write] [resume <id>] <任务>"
---

# dispatch — 模型无关的外部模型调度（零脚本直调）

把合适的任务派给**最合适的外部模型 CLI**：旗舰模型当**只读顾问/审查员**消除盲区，GPT 写后端或做强推理，性价比模型（如 MiniMax / DeepSeek / OpenCode 路由模型）干批量单测、DTO、样板改写等苦力活。

## 1. 参数解析与双模式

参数可任意顺序组合，未指定项走默认：
- 只读示例：`/dispatch 评估这个幂等方案` · `/dispatch high 审一下这个扣币并发 diff` · `/dispatch xhigh 跨站架构怎么拆` · `/dispatch resume <id> 追问第 2 点`
- 派活示例：`/dispatch write gpt 按定稿实现 OrderController 与单测` · `/dispatch write minimax 给这 3 个 DTO 补 builder 和转换单测`

### 双模式边界

| 模式 | 适用场景 | 安全与验收要求 |
| :--- | :--- | :--- |
| **`readonly`**（**默认**） | 独立方案（`/spec`）、交叉审码（`audit`）、深度调研、文案润色 | 严禁写文件/改库；优先启用 CLI 只读沙箱（如 `codex --sandbox read-only`）；`/spec` 与 `audit` 自动调用时**强制只读** |
| **`write`**（须显式指定） | 派 GPT 写后端、派性价比模型补单测/DTO/批量样板修改 | prompt 必须限定**允许修改的目标文件清单**与验收命令；**外部模型完成后，主控必须检查 `git diff` 并亲手跑测验收，绝不盲信直推** |

### 默认思考强度选档（用户手动指定时以用户为准）

| 强度 | 适用场景 | Gemini 默认（`agy`） |
| :--- | :--- | :--- |
| **`low`** | 文案润色、简单概念核对、批量样板/轻调研 | `gemini-4-neon-low` |
| **`medium`**（默认） | 常规代码审查、中小方案、常规后端实现 | `gemini-4-neon-medium` |
| **`high`** | 资金/并发/锁/事务/状态机/DDL 核心方案与深度审码 | `gemini-4-neon-high` |
| **`xhigh`** | 重大架构拆分、跨系统疑难排错、多轮拉锯高危分歧 | `gemini-4-neon-xhigh` |

*(其他已核实 Gemini 系列：`gemini-4-carbon-{low,medium,high}`、`gemini-4-hydrogen-{low,medium,high,xhigh}`；可用 `agy models` 查看最新列表。)*

## 2. 多 Provider 路由（先查本机可用 CLI）

优先读取本机 `~/.claude/bin/README.md`（若存在，记录本机已装 provider、默认首选与网络排障），并用 `Get-Command` 核实目标 CLI 存在后再调用：

- **Gemini / Antigravity（`~/.gemini/bin/agy.exe`）**：
  ```powershell
  [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
  $env:KMODE_DISPATCH_ACTIVE = '1'
  $prompt = Get-Content -LiteralPath $promptFile -Raw -Encoding UTF8
  & "$HOME\.gemini\bin\agy.exe" -p $prompt --model $model --output-format text --print-timeout 600s --disable-slash-commands --add-dir $projectRoot
  # 续聊追加：--resume <conversation_id>
  ```
- **GPT / Codex（`codex`，已安装时）**：
  ```powershell
  # readonly 模式：
  codex exec --sandbox read-only -C $projectRoot -m $model - < $promptFile
  # write 模式（确认范围后）：先 codex exec --help 核实 --sandbox workspace-write 等写权限参数
  ```
- **OpenCode / MiniMax / DeepSeek / 其他 CLI（如 `opencode`、`gemini` 等）**：
  - 首次调用前先运行 `<cli> --help` 核实精确的无头参数、模型参数、只读/可写开关与超时选项，**绝不猜测未核实的 CLI flag**。

## 3. 零脚本 4 条防坑铁律

1. **防递归套娃**：若 `$env:KMODE_DISPATCH_ACTIVE -eq '1'`（或 `$env:AGY_HEADLESS_READONLY -eq '1'`），立即停止外部调用并返回提示。
2. **临时文件传参防转义**：将完整约束 + 任务写入 `%TEMP%\dispatch-prompt-<YYYYMMDD-HHMMSS>.md`（UTF-8 无 BOM），再通过 `Get-Content -Raw` 或 stdin 管道传入，**绝不把含反引号、`$(...)` 或引号的代码直接拼进 shell 字符串**；调用结束后删除临时文件。
3. **强制 UTF-8**：Windows PowerShell 调用前设置 `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`，防止中文乱码。
4. **补挂项目根**：在子目录调用 `agy.exe` 时，向上找 `.agent/config.json` 或 `AGENTS.md` 所在目录并通过 `--add-dir` 传入，确保外部模型读到项目规则。

## 4. 防锚定与验收铁律

- **独立顾问/审查（`readonly`）**：
  - prompt 头部附约束：`你是独立只读顾问：单轮交成品、不提问、结论带 file:line 或权威出处、不执行任何写操作`。
  - **方案阶段（`/spec`）**：只传用户原话、需求原始资料与客观事实，**严禁喂入主控草稿与倾向**。
  - **审码阶段（`audit`）**：只传 diff 范围、定稿路径（契约）、高危文件清单与 `~/.agents/kmode/skills/{audit,redline}/SKILL.md`，**严禁喂入主控结论与推理**，要求对抗式找错。
  - 同一议题最多 **2 轮**；主控必须亲手回读核实关键 `file:line`；**偏好项不算共识，单列问用户**。
- **派活写码（`write`）**：
  - prompt 写清目标文件白名单、输入输出契约、禁改范围与验证命令；干完后主控跑 `git status --short` / `git diff` 核对无越界与坏味道，再跑单测验收。
- **降级不静默**：外部 CLI 报错、超时、额度耗尽（`429` / `quota`）或地区网络被拒（`location is not supported`）时，连续失败 **2 次**立即降级——`readonly` 改为新开独立只读子代理，`write` 改为由主控自行实现或询问切换 provider，并在汇报中**明标原因与降级来源**。

## 5. 完成条件

- [ ] 汇报标明实际使用的 **provider / 模型 / 思考强度 / 模式（`readonly` 或 `write`）**（或降级说明）。
- [ ] 已清理 `%TEMP%` 临时 prompt 文件；`readonly` 已剥离主控草稿/结论，`write` 已核 `git diff` 并验收。
- [ ] 采纳与不采纳均写清理由；主观偏好单列交用户拍板。
