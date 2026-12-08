# kmode

极简、纯 Markdown、专精 **Claude Code** 的个人后端研发技能套件（原 `zengbh-mode` v4 演进版）。

- **0 脚本 / 0 新增 hook**：彻底告别门禁脚本维护，保留零依赖 Git 原生命令、外部模型 CLI 直调与 Claude Code 内置工具。
- **人当编排器 + Markdown 做通信总线**：主脑聊透产出**自包含施工级 Spec**，确认后可通过 `claude://code/new` 直接在 **Claude Desktop** 拉起干净新会话按图施工（免复制粘贴）。
- **双层 15 单词技能**：7 个手动编排（`disable-model-invocation: true`，不占常驻描述预算）+ 8 个自动纪律（顺口可自动触发，也可手敲 `/<name>`，且可被编排层复用）。

## 安装与卸载（Windows PowerShell）

```powershell
# 一键平铺 Junction 到 ~/.claude/skills/（自动清理旧版 zengbh-mode 链接）
pwsh -File .\install.ps1

# 卸载全部 kmode 链接
pwsh -File .\install.ps1 -Uninstall
```

macOS / Linux 可将 `skills/*` 逐个 `ln -s` 到 `~/.claude/skills/`。安装后在 Claude Code 中运行 `/context` 确认 8 个自动层技能的描述未被截断。

## 主路径（无参自动发现 + 确认即衔接）

```text
/grill（拷问 + 实时更新术语表）
  └─▶ /spec（自包含施工级定稿 + dispatch 独立方案 → 确认后 claude://code/new 开新会话）
        └─▶ /build（无参自动扫活期定稿，原位勾选测试，自动走 tdd / redline / audit）
              └─▶ /deliver（无参自动按状态走提测或上线，git cherry -v + range-diff + TODO 清单）
                    └─▶ /retro（沉淀 .agent/solutions/ + 7 维环境复盘）
```

## 15 个技能速查

### 手动编排层（7 个，均 `disable-model-invocation: true`）

| 命令 | 定位 | 关键特性 |
| :--- | :--- | :--- |
| `/grill` | 需求与方案拷问 | 设计树前沿分轮发问；缺事实派只读子代理；跨角色议题先对内讲透；实时更新 `.agent/glossary.md` |
| `/spec` | 施工级自包含定稿 | 扫 `solutions/` 历史坑；`ponytail` 最小方案阶梯；重要方案调 `dispatch`；确认后一键开新会话 |
| `/build` | 交互式单窗口施工 | 无参自动发现定稿；无文件数门槛；显式调 `tdd`/`redline`/`audit`；原位勾选测试；`shortcut:` 注释 |
| `/deliver` | 提测与上线交付 | 无参自动识别提测/上线；`git fetch` → `git cherry -v` → `git range-diff`；按仓模板出 TODO 清单 |
| `/retro` | 复利沉淀与环境复盘 | 写 `.agent/solutions/<主题>.md` 并清理过期/冲突；7 维复盘精简规则 |
| `/handoff` | 跨会话交接单 | 写 `%TEMP%` 归档 + `latest` 指针；确认一键开新会话；新窗 `/handoff resume` 零复制续接 |
| `/codify` | 文档格式与规则拷问 | 首次产出交付文档落盘 `.agent/templates/doc-<类型>.md`；修订规则套用 `writing-for-agents` 标尺 |

### 自动纪律 / 原子层（8 个，可自动触发，也可手敲 `/<name>`）

| 技能 | 定位 | 关键特性 |
| :--- | :--- | :--- |
| `dispatch` | 跨模型调度派活 | **模型无关**（Gemini / GPT / MiniMax / OpenCode 等）；`readonly` 顾问/审查 + `write` 派活写码；零脚本直调，可指定模型与 `low/medium/high/xhigh` |
| `tdd` | 垂直切片红绿循环 | 测公共边界 seam；禁 mock 内部类与同义反复测试；重构挪到审查期 |
| `redline` | 后端 7 类高危防线 | 资金/锁/幂等/事务/状态机/脏数据/对账 + 防松动底线 + 5 行业务仓常驻红线模板 |
| `audit` | 双轴隔离审码 | `git status --porcelain` + UTF-8 单行快扫 + 内置 `Grep(multiline)` + diff 外调用方检查 + 双轴分栏 + `dispatch` 证伪 + `质疑表演` 熔断 |
| `diagnose` | 系统化根因排错 | 硬红循环 → 最小化 → 先亮假设 → 性能基线分支 → 改前 grep 全量调用方 → 回归锁死 |
| `know-how` | 答疑与讲透 | 代码 + 运行时（部署版本/配置/数据/日志）查证；联调先排 5 类非代码原因；测试环境直接查、生产与预发先问；确认是 bug 转 `diagnose` |
| `data` | 查数分析 | 开工 3 行亮口径 + 8 条证据铁律 + 对话结论表 + 可重跑 SQL 落盘 |
| `research` | 只读深度调研 | `context: fork` 独立子代理；老代码 `git log`/调用链解释；三方文档锁版本查一手源 |

## 业务仓约定（可选，缺失不报错）

- `.agent/config.json`：读取 `base`、`test_cmd`
- `.agent/glossary.md`：项目领域术语表（含 `_Avoid_` 易混词，建议 ≤ 8 KB）
- `.agent/solutions/`：已实证踩坑案例库
- `.agent/specs/`：定稿与本地 TODO 上线清单（已 gitignore，不再建 `.log.md`）
- `.agent/templates/doc-<类型>.md`：首次拷问落盘的交付文档格式约定
- 本机私有顾问清单（可选）：`~/.claude/bin/README.md`（记录已装外部 CLI 与网络排障说明）
