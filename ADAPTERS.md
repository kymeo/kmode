# ADAPTERS — 非 Claude Code 环境（Codex CLI / Antigravity CLI）适配说明

kmode 的技能正文按 **Claude Code** 的工具与链接写成。本文件给出同一条纪律在 **Codex CLI** 与 **Antigravity CLI（agy）** 下的对应做法或降级方案。

> **Claude Code 环境忽略本文件**：正文里的 Claude 专有写法在 Claude Code 下保持原样，不做任何改动。

## 0. 先判断当前宿主

| 宿主 | 判据 |
| :--- | :--- |
| Claude Code | 会话里有 `Agent` / `AskUserQuestion` / `Skill` 工具与 `claude://` 协议；技能用 `/<name>` 调 |
| Codex CLI | 会话上下文出现 `<skills_instructions>`（含 `### Skill roots` 与每个技能的 `file:` 路径）；显式调用写 `$<name>` |
| Antigravity CLI（agy） | 技能以斜杠命令 `/<name>` 出现；`/skills` 可列出、`/skills reload` 可热刷新 |

拿不准时按"未知宿主"处理：凡是需要 Claude 专有工具的步骤，一律走第 2 节的降级方案，并在汇报里写明降级来源。

## 1. 技能发现与手动调用（已核实）

### Codex CLI（`codex-cli 0.175.0`，本机实测）

- 原生支持 `SKILL.md` 形式的技能：一个技能 = 一个目录，内含 `SKILL.md`（YAML frontmatter + 正文）。
- 发现目录（实测 `codex debug prompt-input` 输出的 `### Skill roots`）：
  - 用户级 `$CODEX_HOME/skills`（未设 `CODEX_HOME` 时为 `~/.codex/skills`）；系统技能在 `~/.codex/skills/.system`。
  - 项目级 `<cwd>/.agents/skills`，并会从 cwd 向上回溯到仓库根（实测在子目录运行时仍能发现上层 `.agents/skills`）。
  - `~/.agents/skills`：官方文档列为当前用户级路径，本机未实测（不允许写仓库外目录），需要时用 `install.ps1 -CodexSkillsRoot` 指过去。
- frontmatter：加载器只要求 `name` + `description`；**未知键不会导致加载失败**（实测 `bogus-field` 仍被加载）。
  - `disable-model-invocation` **不生效**（实测带该字段的技能仍被注入"Available skills"）。
  - `argument-hint` 被忽略（实测注入条目里只有 name / description / file 路径）。
  - 仅手动：技能目录下的 `agents/openai.yaml` 写 `policy.allow_implicit_invocation: false`（实测该技能不再注入；按官方文档仍可用 `$<name>` 调）。kmode 的 5 个手动技能（build/deliver/handoff/retro/spec）已带此文件，Claude Code 与 agy 不读它。
- 手动调用：`$<name>`（例：`$audit`）；也可用 `codex debug prompt-input "hi"` 确认技能已被发现、描述是否被裁剪。
- `install.ps1 -Tool codex` 用 **Junction**（实测 Codex 能发现 Junction 指向的技能目录）。

### Antigravity CLI（agy）

- 原生支持 `SKILL.md`：技能 = `skills/<name>/SKILL.md`。
- 发现目录（官方文档 + 本机已装技能）：
  - 全局 `~/.gemini/config/skills/<name>/SKILL.md`（与 App 共享；本机已有 docx/pdf/pptx/xlsx 实证）。
  - CLI 专属 `~/.gemini/antigravity-cli/skills/`、`~/.gemini/skills/`。
  - 工作区 `<workspace>/.agents/skills/<name>/SKILL.md`（兼容 `.agent/`、`_agents/`、`_agent/`），从 cwd 向上回溯到仓库根。
  - 清单登记：`~/.gemini/config/skills.json` 或 `<workspace>/.agents/skills.json` 的 `entries[].path`（目录**只扫一层**）。
- frontmatter：官方文档只要求 `description`（必填）与 `name`（可选，默认目录名）。多余字段不报错（实测 `agy plugin validate` 对 `disable-model-invocation` / `argument-hint` / 未知键均无告警）。**`disable-model-invocation: true` 生效**（2026-12-09 实测：经 `skills.json` 登记后，agy 列出的可用技能只有 9 个自动技能，5 个手动技能不在其中）；手动技能能否在 TUI 用 `/<name>` 调起未实测。`argument-hint` 语义 UNVERIFIED。
- 手动调用：CLI TUI 里每个技能自动变成斜杠命令 `/<name>`；`/skills` 列出、`/skills reload` 热刷新。
- **agy 不跟随 Junction**：实测 `agy plugin validate` 统计技能时跳过了 Junction 技能目录（1 个真实目录 + 1 个 Junction → 只算 1 个）。因此 `install.ps1 -Tool agy` 不用 Junction，改为在 `~/.gemini/config/skills.json` 登记一条指向本仓库 `skills/` 的 `path`（绝对路径）。

## 2. Claude 专有能力 → 对应 / 降级

| Claude Code 能力 | 出现位置 | Codex CLI | Antigravity CLI（agy） |
| :--- | :--- | :--- | :--- |
| `Agent` 工具（fresh / fork 子代理、`model`、`effort`、`isolation: worktree`） | `dispatch` | 会话若暴露子代理工具（如 `spawn_agent` / `send_message` / `followup_task`）就用它：fresh = 不带上下文的新任务，需要本会话背景才用 fork 类参数。是否可用取决于版本与 feature（`codex features list` 里 `multi_agent`=deprecated/true、`multi_agent_v2`=stable/false）。不可用时用 `codex exec`（无头、独立上下文、stdin 传材料）当 fresh 执行者；需要继承背景的续作改在主会话顺序执行（**审查与独立方案禁止用 fork**）。worktree 隔离用 `codex --worktree` 或手工 `git worktree add` | 自定义代理放 `agents/<name>.md`，用 `agy --agent <name>` 选会话代理、`agy agents` 列出（本机当前为空）。子代理/后台任务是否可用取决于版本与已启用插件（UNVERIFIED）。不可用时：经 `dispatch` 派另一个 CLI（claude / codex），或在主会话顺序执行 |
| `AskUserQuestion`（提问框） | `grill`、`deliver` | 无等价工具（`default_mode_request_user_input` 为 under development/false）→ 用**编号选项**在正文问：`1) … 2) … 3) …` + "其他"，每轮 ≤ 4 题，等用户回复再继续 | 未见等价工具（UNVERIFIED）→ 同样用编号选项 |
| `Skill` 工具 / 技能间互调 | 各技能 | `<skills_instructions>` 里每个技能都带 `file:` 绝对路径 → 直接读目标 `SKILL.md` 后照做；显式调用写 `$<name>` | 技能名+描述已在上下文，正文按需加载；互调时读目标 `SKILL.md`（用 `/skills` 或文件搜索定位），或请用户敲 `/<name>` |
| 内置 `Grep` 工具（尤其 `multiline: true`） | `audit`（跨行空 `catch`） | 用 shell：`rg -U --multiline-dotall -n 'catch\s*\([^)]*\)\s*\{\s*\}' <文件…>`；PATH 里没有 `rg` 时用 PowerShell 兜底：逐文件 `Get-Content -Raw` 后 `[regex]::Matches` 跨行匹配 | 交互会话可跑终端时同上；**无头 `-p` 模式不能执行终端命令**（dispatch 已实测）→ 用文件查看工具逐个读改动文件人工找跨行空 `catch`，或把这一步经 `dispatch` 派给能跑命令的 CLI |
| `claude://code/new` / `claude-cli://open` + 会话提议卡片 | `spec`、`handoff`、`dispatch` | 无 URI、无卡片 → 只**提议**并给出可复制命令：`codex -C <项目根> '$build .agent/specs/<任务>.md'`；要延续本会话背景用 `codex resume --last` / `codex fork --last` | 无 URI、无卡片 → 提议命令：`agy --prompt-interactive "/build .agent/specs/<任务>.md" --add-dir <项目根>`（新会话预填首条提示），或请用户另开终端跑 `agy` |
| `Workflow`（多代理编排） | `dispatch` | 无等价物 → 仍"仅在用户明确授权时"使用，否则降级为并行子代理 / 并行 CLI / 顺序执行 | 同左 |
| Claude Code 内置 `/review`、`/code-review`（`audit` 明确避开） | `audit` | Codex 有 `codex review` → 继续避开，统一走 `$audit` | 无对应（UNVERIFIED）→ 继续走 `/audit` |
| `/context`（确认描述未被截断） | `install.ps1` 提示、README | `codex debug prompt-input "hi"` → 看 `<skills_instructions>` 的 skill roots 与 Available skills | `/skills` 列出技能与来源；`/skills reload` 刷新 |
| `~/.claude/bin/README.md`（本机私有顾问清单 / 排障） | `dispatch` | 该文件可能不存在 → 存在才读，不存在就跳过并说明（本来就是可选） | 同左 |
| `%TEMP%` 临时目录 + PowerShell 命令 | `handoff`、`data`、`dispatch` | shell 可用 PowerShell，`$env:TEMP` 照常 | 交互会话按权限可执行终端；无头 `-p` 不能执行终端命令 → 用文件写入工具按绝对路径写到 `%TEMP%`，或把命令交回用户 / 另一个 CLI |
| frontmatter `disable-model-invocation` | 5 个手动编排技能 | **不生效** → 已用 `agents/openai.yaml`（`policy.allow_implicit_invocation: false`）替代，实测有效 | **生效**（实测，见第 1 节） |
| frontmatter `argument-hint` | 多个技能 | 被忽略（实测）→ 参数直接跟在 `$<name>` 后面用自然语言写 | 语义 **UNVERIFIED** → 视为忽略，同左 |
| 正文里的 `/<name>` 写法（`/build`、`/grill`…） | 各技能 | 改成 `$<name>`，或直接读该技能 `SKILL.md` | 保持 `/<name>`（斜杠命令） |
| 正文里的仓库绝对路径（如 `~/.agents/kmode/skills/build/SKILL.md`） | `deliver` | 仓库不在该位置时，改用技能清单里的 `file:` 路径；找不到就按 `build` 正文要点执行并说明 | 用 `/skills` 或文件搜索定位；找不到同上 |
| 模型 / 档位传参 | `dispatch` | `-m <model>` + `-c model_reasoning_effort=<low\|medium\|high\|xhigh>`；`max` 仍只在用户指定时用 | `--model <name>` + `--effort <low\|medium\|high\|xhigh\|max>`（`agy --help` 实测有 `--effort`）；dispatch 里"档位写进模型名"只适用于**把 agy 当外部执行者**时 |

## 3. dispatch 在 codex / agy 下的规则

- **防递归照旧**：同一条命令里先设 `$env:KMODE_DISPATCH_ACTIVE = '1'` 再调外部 CLI；发现该变量已是 `1` 就说明自己是被派发者，立刻停止外部调用。
- **宿主即执行者时不得自派**：在 codex 里运行时**不要再调 `codex`**（含 `codex exec`），在 agy 里运行时**不要再调 `agy`**（含 `agy -p`）——会自我递归。改派另一个 CLI（codex 宿主 → `agy` / `claude`；agy 宿主 → `codex` / `claude`），或按第 5 节降级在主会话顺序执行。
- **执行者表替换**：Claude 子代理（fresh / fork）按第 2 节映射；"独立会话 / 会话提议卡片"改为"打印命令由用户开新会话"；Workflow 一律降级。
- **不变的部分**：默认只读与 `write` 白名单、任务说明 5 项必填、返回契约（结论 / 发现 / 未知与检索范围 / `needs_decision`）、防锚定、并行分栏不合并重排、回读验收、降级不静默、临时目录 `%TEMP%\dispatch-<YYYYMMDD-HHMMSS>\` 与 `brief.md`。
- **外部执行者的既有实测结论照旧**：调 codex 用 `--approve-for-me`（不能与 `--sandbox` 同用，结束后 `git status --short` 核越界）；调 agy 用 `-p` + `--disable-slash-commands` + `--add-dir` + `--print-timeout`，无头模式默认不让它跑终端命令；只有 `write` 或必须跑命令的任务才追加 `--dangerously-skip-permissions`。

## 4. 逐技能注意点

| 技能 | 非 Claude Code 下的差异 |
| :--- | :--- |
| `grill` | 提问框 → 编号选项；其余（三档分流、术语表原位更新）不变 |
| `spec` | 末尾"一键开新会话"改为打印 `codex -C …` / `agy --prompt-interactive …` 命令由用户执行；第二顾问交叉仍走 `dispatch` |
| `build` | 无 Claude 专有工具；`/deliver`、`/grill` 等衔接语改成宿主写法（`$name` 或 `/name`） |
| `deliver` | 多份定稿点选从 `AskUserQuestion` 改为编号列表；引用的 `build` 技能路径按第 2 节定位 |
| `audit` | 跨行空 `catch` 扫描改 `rg -U` / PowerShell 正则 / 人工读文件；"避开内置 review"在 codex 下指避开 `codex review` |
| `handoff` | `%TEMP%` 落盘在 agy 无头模式下改用文件写入工具；"一键开新会话"改为打印命令 |
| `dispatch` | 见第 3 节 |
| `how` / `diagnose` / `data` / `tdd` / `redline` / `retro` / `rules` | 只用到通用能力（读文件、跑命令、git、`%TEMP%`、规则文件），按第 2 节的通用降级即可；`rules` 里的硬链接校验（`fsutil hardlink list`）需要能跑终端命令 |

## 5. 已知限制

1. 手动技能：codex 靠 `agents/openai.yaml` 隐藏、agy 认 `disable-model-invocation`，两边都已实测不进自动清单；但在 agy TUI 里用 `/<name>` 手动调起尚未实测。
2. `argument-hint` 两边都不保证生效 → 参数用自然语言跟在技能名后。
3. 描述预算：codex 官方文档称技能清单有预算（超出按优先级裁剪，二手转述，标 UNVERIFIED）；agy 自定义预算 20,000 tokens（技能与子代理 / workflow / MCP 工具共享，超出只留名称）。kmode 14 条中文长描述可能被裁剪 → 装完用 `codex debug prompt-input` / `/skills` 核实。
4. agy 不跟随 Junction（`agy plugin validate` 实测）→ `-Tool agy` 走 `skills.json` 登记；全局 `~/.gemini/config/skills/` 扫描是否与插件扫描同一实现 **UNVERIFIED**，所以不要手工往那里放 Junction。
5. agy 的 `~/.agents/skills` 用户级发现（其 changelog 提到）与 codex 的 `~/.agents/skills` 用户级路径（官方文档）本次都**未实测**（不允许写仓库外目录）。
6. 技能正文未逐个改写：`Agent`、`AskUserQuestion`、`Grep(multiline)`、`claude://` 等字面写法仍在正文里，需按本文件映射。

## 6. 证据

**Codex（本机实测，codex-cli 0.175.0）**

- `codex --help` / `codex --version` / `codex features list` / `codex debug prompt-input --help`。
- `codex debug prompt-input "hello"` 输出含 `<skills_instructions>`：`### Skill roots` 出现 `~/.codex/skills/.system`；在仓库内临时 `.agents/skills/` 放探针技能后出现 `r1 = …/.agents/skills`；从更深子目录运行仍能发现（向上回溯）；`CODEX_HOME` 指向临时目录时出现 `<CODEX_HOME>/skills` 根，且 **Junction 技能被发现**。
- 探针结论：带 `disable-model-invocation: true` + `argument-hint` 的技能仍被注入；带未知键 `bogus-field` 的技能仍被加载；带 `agents/openai.yaml`（`policy.allow_implicit_invocation: false`）的技能**未**出现在注入列表。
- 随包文档：`~/.codex/skills/.system/skill-creator/SKILL.md`（技能结构、`$skill-name` 显式调用）、`references/openai_yaml.md`（`policy.allow_implicit_invocation`）、`skill-installer/SKILL.md`（安装到 `$CODEX_HOME/skills`）、`scripts/quick_validate.py`（允许的 frontmatter 键：`name`、`description`、`license`、`allowed-tools`、`metadata`）。
- `codex.exe` 字符串：能力位置 `codex-home-skills` / `.agents/skills` / `user-agent-skills` / `system-skills`（`exec-server/src/discoverV2/capability_locations.rs`）、`---frontmatter is not a YAML mapping`。
- 官方文档：`https://developers.openai.com/codex/skills`（本沙箱抓取返回 403）；可读镜像 `https://developers.openai.ac.cn/codex/skills` 与 `https://github.com/Bosh-Kuo/awesome-agent-toolkit` 的转述表（项目 `.agents/skills`、用户 `~/.agents/skills`、旧用户路径 `$CODEX_HOME/skills`、打包 `$CODEX_HOME/skills/.system`）——二手证据。

**Antigravity CLI（本机 agy + 官方文档）**

- `agy --help`（`--agent`、`--effort`、`--print`、`--prompt-interactive`、`--disable-slash-commands`、`--add-dir`、`--conversation`；子命令 `agents`、`plugin`、`mcp`…）、`agy agents`（当前为空）、`agy help plugin`、`agy plugin validate --help`、`agy plugin list --json`。
- `agy plugin validate <临时插件> --json`：3 个技能（含 `disable-model-invocation` / `argument-hint` / 未知键）**无告警**；缺 `description` → warning；frontmatter 非法 YAML → error 且跳过；**Junction 技能目录不计入**（1 真实 + 1 Junction → `skills: 1`）。
- 本机已装实证：`~/.gemini/config/skills/{docx,pdf,pptx,xlsx}/SKILL.md`、`~/.gemini/config/skills.json`（`entries[].path`）、`~/.gemini/config/plugins/notion/skills/*`。
- 随包文档：`~/.gemini/antigravity-cli/builtin/skills/agy-customizations/SKILL.md` 及 `docs/skills.md`、`docs/json_configs.md`、`docs/plugins.md`、`docs/rules.md`。
- 官方在线文档（已抓取）：`https://antigravity.google/docs/skills.md`、`https://antigravity.google/docs/customization-discovery.md?tab=cli`。
- `agy.exe` 字符串：`{appDataDir}/skills/{skill_name}/SKILL.md`、`{workspace}/.agents/skills/{skill_name}/SKILL.md`、`skills/*/SKILL.md`、`agents/*/agent.md`、`yaml:"disable-model-invocation"`、changelog 片段"Added discovery of user-global skills in `~/.agents/skills`"。

