<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="kmode：纯 Markdown 个人后端研发技能套件；14 份 SKILL.md 挂载到 Claude Code、Codex CLI 与 Antigravity 三个宿主。">
</p>

**kmode**（原 `zengbh-mode` v4 演进版）把「需求对齐 → 定稿 → 施工 → 交付 → 复盘」这条主路径和 9 条工程纪律写成 14 个 `SKILL.md`，挂进 **Claude Code**、**Codex CLI**、**Antigravity CLI** 就能用。

- **0 脚本 / 0 hook** —— 只有 Markdown、Git 原生命令和外部模型 CLI，没有门禁脚本要维护。
- **人当编排器，Markdown 当通信总线** —— `/spec` 产出自包含的施工级定稿，确认后可通过 `claude://code/new` 直接在 Claude Desktop 拉起干净新会话按图施工。
- **双层技能** —— 5 个手动编排（`disable-model-invocation: true`，不占常驻描述预算）+ 9 个自动纪律（顺口自动触发，也可手动调用）。

最快路径：`pwsh -File .\install.ps1 -Tool all`，然后在会话里敲 `/grill`（Codex 写 `$grill`）。

<p align="center">
  <img src="./assets/readme/workflow.svg" width="100%" alt="kmode 主路径：/grill → /spec → /build → /deliver → /retro；实心为手动编排，空心为自动纪律；/handoff 为手动技能但不在主路径上；下方是 9 个自动纪律技能。">
</p>

## 安装

```powershell
# Claude Code（默认）：Junction 平铺到 ~/.claude/skills/，并清理旧版 zengbh-mode 链接
pwsh -File .\install.ps1

# Codex CLI：Junction 平铺到 $CODEX_HOME/skills（未设 CODEX_HOME 时为 ~/.codex/skills）
pwsh -File .\install.ps1 -Tool codex

# Antigravity CLI：把本仓库 skills/ 登记进 ~/.gemini/config/skills.json（agy 扫描不跟随 Junction）
pwsh -File .\install.ps1 -Tool agy

# 三个一起装 / 只预演不落盘 / 按工具卸载
pwsh -File .\install.ps1 -Tool all
pwsh -File .\install.ps1 -Tool all -WhatIf
pwsh -File .\install.ps1 -Tool all -Uninstall
```

可选参数：`-TargetRoot`（Claude，默认 `~/.claude/skills`）、`-CodexSkillsRoot`（例如指向 `~/.agents/skills`）、`-AgyConfigDir`（默认 `~/.gemini/config`）。macOS / Linux 把 `skills/*` 逐个 `ln -s` 到 `~/.claude/skills/` 即可。

装完先确认技能真的被发现了：

| 宿主 | 手动调用 | 确认已加载 |
| :--- | :--- | :--- |
| Claude Code | `/grill` | `/context` 看 9 个自动技能的描述有没有被截断 |
| Codex CLI | `$grill` | `codex debug prompt-input "hi"` 看 `<skills_instructions>` 里的 skill roots 与 Available skills |
| Antigravity CLI | `/grill` | `/skills` 列出技能与来源，`/skills reload` 热刷新 |

## 技能

一个技能 = 一个目录 + 一份 `SKILL.md`（YAML frontmatter + 正文），没有脚本与依赖。触发条件、流程与红线都在各自的 `SKILL.md` 里。

### 手动编排（5 个，仅手动触发）

| 命令 | 定位 |
| :--- | :--- |
| [`/spec`](./skills/spec/SKILL.md) | 核实现状，产出自包含的施工级定稿 `.agent/specs/<任务>.md` |
| [`/build`](./skills/build/SKILL.md) | 交互式单窗口施工：无参自动发现定稿，按需走 tdd / redline / audit |
| [`/deliver`](./skills/deliver/SKILL.md) | 提测与上线：`git cherry -v` + `range-diff` 核对补丁，出 TODO 上线清单 |
| [`/retro`](./skills/retro/SKILL.md) | 把已实证的坑写进 `.agent/solutions/`，并做 7 维环境复盘 |
| [`/handoff`](./skills/handoff/SKILL.md) | 跨会话交接单：写 `%TEMP%` + `latest` 指针，新窗口 `resume` 零复制续接 |

### 自动纪律（9 个，顺口自动触发，也可手动调用）

| 技能 | 定位 |
| :--- | :--- |
| [`grill`](./skills/grill/SKILL.md) | 需求对齐唯一入口：先查事实，只问人定不了的问题，维护术语表 |
| [`dispatch`](./skills/dispatch/SKILL.md) | 统一派发层：选执行者与档位、写自包含任务说明、并行与降级、回读验收 |
| [`tdd`](./skills/tdd/SKILL.md) | 垂直切片红绿循环，测公共边界 seam，禁同义反复测试 |
| [`redline`](./skills/redline/SKILL.md) | 后端 7 类高危防线：资金、锁、幂等、事务、状态机、脏数据、对账 |
| [`audit`](./skills/audit/SKILL.md) | 代码审查：机械快扫 + 两个隔离视角并行 + 跨模型证伪 + 回读核实 |
| [`diagnose`](./skills/diagnose/SKILL.md) | 根因排错：先建红循环再查因，性能问题走基线分支 |
| [`how`](./skills/how/SKILL.md) | 答疑与讲透：查代码与运行时事实，三方文档锁版本查一手源 |
| [`data`](./skills/data/SKILL.md) | 查数分析：开工先亮口径，8 条证据铁律，生产与预发先问 |
| [`rules`](./skills/rules/SKILL.md) | 改 CLAUDE.md / AGENTS.md / SKILL.md 时的写作纪律与层级归属 |

## 多宿主与已知限制

kmode 正文按 Claude Code 写成，在 Codex CLI 与 Antigravity CLI 里同样能发现并调用；Claude 专有工具与链接按 [`ADAPTERS.md`](./ADAPTERS.md) 对应或降级，Claude Code 行为完全不变。以下为 2026-12-09 实测：

- **手动技能**：Codex 不认 `disable-model-invocation`，改用技能目录下的 `agents/openai.yaml`（`policy.allow_implicit_invocation: false`）；agy 认该字段。两边都只自动加载 9 个技能。
- **agy 不跟随 Junction**：`-Tool agy` 走 `skills.json` 登记，不要手工往 `~/.gemini/config/skills/` 放 Junction。
- **描述预算**：Codex 技能清单有预算，agy 自定义预算 20,000 tokens（与子代理 / workflow / MCP 共享），14 条中文长描述可能被裁剪 —— 用上表的方式核实。
- **未实测**：`~/.agents/skills` 作为 Codex / agy 的用户级发现路径本次没测（沙箱不允许写仓库外目录）；默认装到已实测的 `$CODEX_HOME/skills`，需要时用 `-CodexSkillsRoot` 指过去。
- **正文未逐个改写**：`Agent`、`AskUserQuestion`、`Grep(multiline)`、`claude://` 等写法仍在正文里，按 `ADAPTERS.md` 映射。
- **参数**：`argument-hint` 两边都不保证生效，参数用自然语言跟在技能名后。

## 业务仓约定（可选，缺失不报错）

| 路径 | 作用 |
| :--- | :--- |
| `.agent/config.json` | 读取 `base`、`test_cmd` |
| `.agent/glossary.md` | 领域术语表（含 `_Avoid_` 易混词，建议 ≤ 8 KB） |
| `.agent/solutions/` | 已实证的踩坑案例库 |
| `.agent/specs/` | 定稿与本地 TODO 上线清单（已 gitignore） |
| `.agent/templates/doc-<类型>.md` | 交付文档格式约定 |

## License

[MIT](./LICENSE) · 第三方来源与许可见 [`NOTICE`](./NOTICE) 与 [`LICENSES/`](./LICENSES)
