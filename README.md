# kmode

极简、纯 Markdown、专精 **Claude Code** 的个人后端研发技能套件（原 `zengbh-mode` v4 演进版）。

- **0 脚本 / 0 新增 hook**：彻底告别门禁脚本维护，保留零依赖 Git 原生命令、外部模型 CLI 直调与 Claude Code 内置工具。
- **人当编排器 + Markdown 做通信总线**：主脑聊透产出**自包含施工级 Spec**，确认后可通过 `claude://code/new` 直接在 **Claude Desktop** 拉起干净新会话按图施工（免复制粘贴）。
- **双层 14 单词技能**：5 个手动编排（`disable-model-invocation: true`，不占常驻描述预算）+ 9 个自动纪律（顺口可自动触发，也可手敲 `/<name>`，且可被编排层与其他技能调用）。

## 安装与卸载（Windows PowerShell）

```powershell
# 一键平铺 Junction 到 ~/.claude/skills/（自动清理旧版 zengbh-mode 链接）
pwsh -File .\install.ps1

# 卸载全部 kmode 链接
pwsh -File .\install.ps1 -Uninstall
```

macOS / Linux 可将 `skills/*` 逐个 `ln -s` 到 `~/.claude/skills/`。安装后在 Claude Code 中运行 `/context` 确认 9 个自动层技能的描述未被截断。

## 在 Codex / Antigravity 中使用

kmode 正文按 Claude Code 写成；在 **Codex CLI** 与 **Antigravity CLI（agy）** 里同样能发现并调用这些技能，Claude 专有工具与链接按 [`ADAPTERS.md`](./ADAPTERS.md) 对应或降级（Claude Code 行为完全不变）。

```powershell
# Codex：Junction 平铺到 $CODEX_HOME/skills（未设 CODEX_HOME 时为 ~/.codex/skills）
pwsh -File .\install.ps1 -Tool codex

# Antigravity CLI：在 ~/.gemini/config/skills.json 的 entries 登记本仓库 skills/ 目录（不建 Junction）
pwsh -File .\install.ps1 -Tool agy

# 三个工具一起装（claude 默认行为不变）
pwsh -File .\install.ps1 -Tool all

# 预演：只打印将要做的操作，不落盘
pwsh -File .\install.ps1 -Tool all -WhatIf

# 按工具卸载
pwsh -File .\install.ps1 -Tool all -Uninstall
```

可选参数：`-CodexSkillsRoot <目录>`（例如指向 `~/.agents/skills` 或某个项目的 `.agents/skills`）、`-AgyConfigDir <目录>`（默认 `~/.gemini/config`）、`-TargetRoot`（Claude，默认 `~/.claude/skills`）。

### 装完怎么确认、怎么手动调用

| 工具 | 手动调用 | 确认已加载 |
| :--- | :--- | :--- |
| Codex CLI | `$<技能名>`（如 `$audit`） | `codex debug prompt-input "hi"` → 看 `<skills_instructions>` 里的 skill roots 与 Available skills |
| Antigravity CLI | `/<技能名>`（如 `/audit`） | 会话里敲 `/skills`（列出技能与来源），`/skills reload` 热刷新 |

### 已知限制

- 5 个手动技能：Codex 不认 `disable-model-invocation`，已在其技能目录加 `agents/openai.yaml`（`policy.allow_implicit_invocation: false`）；agy 认该字段。两边实测都只自动加载 9 个技能（2026-12-09）。
- `argument-hint` 两边都不保证生效，参数用自然语言跟在技能名后。
- 描述预算：Codex 技能清单有预算、agy 自定义预算 20,000 tokens（与子代理 / workflow / MCP 共享），kmode 14 条中文长描述可能被裁剪 → 用上表方式核实。
- agy 的技能扫描**不跟随 Junction**（`agy plugin validate` 实测跳过），所以 `-Tool agy` 用 `skills.json` 登记而不是 Junction；不要手工往 `~/.gemini/config/skills/` 放 Junction。
- Codex 的 `~/.agents/skills`（官方文档列为当前用户级路径）与 agy 的 `~/.agents/skills` 用户级发现本次都未实测（沙箱不允许写仓库外目录）；默认装到已实测的 `$CODEX_HOME/skills`，需要时用 `-CodexSkillsRoot` 指过去。
- 技能正文未逐个改写：`Agent`、`AskUserQuestion`、`Grep(multiline)`、`claude://` 等字面写法仍在正文里，按 `ADAPTERS.md` 映射。

## 主路径（无参自动发现 + 确认即衔接）

```text
/grill（拷问 + 实时更新术语表）
  └─▶ /spec（自包含施工级定稿 + dispatch 独立方案 → 确认后 claude://code/new 开新会话）
        └─▶ /build（无参自动扫活期定稿，原位勾选测试，自动走 tdd / redline / audit）
              └─▶ /deliver（无参自动按状态走提测或上线，git cherry -v + range-diff + TODO 清单）
                    └─▶ /retro（沉淀 .agent/solutions/ + 7 维环境复盘）
```

## 14 个技能速查

### 手动编排层（5 个，均 `disable-model-invocation: true`）

| 命令 | 定位 | 关键特性 |
| :--- | :--- | :--- |
| `/spec` | 施工级自包含定稿 | 扫 `solutions/` 历史坑；`ponytail` 最小方案阶梯；重要方案调 `dispatch`；确认后一键开新会话 |
| `/build` | 交互式单窗口施工 | 无参自动发现定稿；无文件数门槛；显式调 `tdd`/`redline`/`audit`；原位勾选测试；`shortcut:` 注释 |
| `/deliver` | 提测与上线交付 | 无参自动识别提测/上线；`git fetch` → `git cherry -v` → `git range-diff`；按仓模板出 TODO 清单 |
| `/retro` | 复利沉淀与环境复盘 | 写 `.agent/solutions/<主题>.md` 并清理过期/冲突；7 维复盘精简规则 |
| `/handoff` | 跨会话交接单 | 写 `%TEMP%` 归档 + `latest` 指针；确认一键开新会话；新窗 `/handoff resume` 零复制续接 |

### 自动纪律 / 原子层（9 个，可自动触发，也可手敲 `/<name>`）

| 技能 | 定位 | 关键特性 |
| :--- | :--- | :--- |
| `grill` | 需求对齐唯一入口 | 先查事实 → 三档分流（可查事实不问 / 客观可判且可逆则自定并留痕 / 意图、偏好、难逆高危才问人）；业务场景化提问；独立模式与被其他技能调用的嵌入模式；维护术语表与交付文档模板 |
| `dispatch` | 统一派发层 | 执行者：Claude 子代理（fresh/fork）、外部 CLI（agy=Gemini、codex=MiniMax-M4）、独立会话、授权后 Workflow；角色→模型档位表；5 项任务说明 + 返回契约 + 回读验收；单发 / 并行分栏 / 移交；苦力活优先派 MiniMax |
| `tdd` | 垂直切片红绿循环 | 测公共边界 seam；禁 mock 内部类与同义反复测试；重构挪到审查期 |
| `redline` | 后端 7 类高危防线 | 资金/锁/幂等/事务/状态机/脏数据/对账 + 防松动底线 + 5 行业务仓常驻红线模板 |
| `audit` | 代码审查流程 | `git status --porcelain` + UTF-8 单行快扫 + 内置 `Grep(multiline)` + 换行符翻转检查；两个审查视角经 `dispatch` 并行分栏 + 跨模型证伪；4 项证据回读 + 4 级归类 + `质疑表演` 熔断 |
| `diagnose` | 系统化根因排错 | 硬红循环 → 最小化 → 先亮假设 → 性能基线分支 → 改前 grep 全量调用方 → 回归锁死 |
| `how` | 答疑与讲透 | 代码 + 运行时（部署版本/配置/数据/日志）查证；联调先排 5 类非代码原因；三方文档锁版本查一手源；测试环境直接查、生产与预发先问；确认是 bug 转 `diagnose` |
| `data` | 查数分析 | 开工 3 行亮口径 + 8 条证据铁律 + 生产与预发先问 + 口径无法客观判定时调 `grill` + 可重跑 SQL 落盘 |
| `rules` | 规则文件写作纪律 | 改 CLAUDE.md / AGENTS.md / SKILL.md 时触发；5 条写作标尺 + 层级归属 + 硬链接原位改 |

## 业务仓约定（可选，缺失不报错）

- `.agent/config.json`：读取 `base`、`test_cmd`
- `.agent/glossary.md`：项目领域术语表（含 `_Avoid_` 易混词，建议 ≤ 8 KB）
- `.agent/solutions/`：已实证踩坑案例库
- `.agent/specs/`：定稿与本地 TODO 上线清单（已 gitignore，不再建 `.log.md`）
- `.agent/templates/doc-<类型>.md`：首次拷问落盘的交付文档格式约定
- 本机私有顾问清单（可选）：`~/.claude/bin/README.md`（记录已装外部 CLI 与网络排障说明）
