# kmode

极简、纯 Markdown、专精 **Claude Code** 的个人后端研发技能套件（原 `zengbh-mode` v4 演进版）。

- **0 脚本 / 0 新增 hook**：彻底告别沉重门禁脚本维护，保留零依赖 Git 原生命令与 Claude Code 内置工具。
- **人当编排器 + Markdown 做通信总线**：主脑聊透产出**自包含施工级 Spec**，交给干净新窗口或 Codex 按图施工。
- **双层 13 单词技能**：7 个手动编排（`disable-model-invocation: true`，不占常驻描述预算、绝不互相调用）+ 6 个自动纪律（顺口可自动触发，也可手敲 `/<name>`，且可被编排层复用）。

## 安装与卸载（Windows PowerShell）

```powershell
# 一键平铺 Junction 到 ~/.claude/skills/（自动清理旧版 zengbh-mode 链接）
pwsh -File .\install.ps1

# 卸载全部 kmode 链接
pwsh -File .\install.ps1 -Uninstall
```

macOS / Linux 可将 `skills/*` 逐个 `ln -s` 到 `~/.claude/skills/`。安装后在 Claude Code 中运行 `/context` 确认 6 个自动层技能的描述未被截断。

## 主路径

```text
/grill（拷问 + 实时更新术语表）
  └─▶ /spec（自包含施工级 .agent/specs/<任务>.md，含 Gemini 独立方案）
        └─▶ 新开干净窗口 /build（单窗口按图施工，原位勾选测试，自动走 tdd / safety / audit）
              └─▶ /ship（提测验收 / git cherry -v + range-diff / TODO 上线清单）
                    └─▶ /retro（沉淀 .agent/solutions/ + 7 维环境复盘）
```

## 13 个技能速查

### 手动编排层（7 个，均 `disable-model-invocation: true`）

| 命令 | 定位 | 关键特性 |
| :--- | :--- | :--- |
| `/grill` | 需求与方案拷问 | 设计树前沿分轮发问；缺事实派只读子代理；跨角色议题先对内讲透；实时更新 `.agent/glossary.md` |
| `/spec` | 施工级自包含定稿 | 扫 `solutions/` 历史坑；重要方案调 Gemini 独立出题；标单向/双向门；末尾附新窗口/Codex 启动指令 |
| `/build` | 交互式单窗口施工 | 无文件数硬门槛；显式调用 `tdd` / `safety` / `audit`；测试在定稿原位勾选防长会话压缩失忆 |
| `/ship` | 提测与上线交付 | `git fetch` → `git cherry -v` → `git range-diff`；只读核生产；按仓模板出极简 TODO 上线清单 |
| `/retro` | 复利沉淀与环境复盘 | 写 `.agent/solutions/<主题>.md` 并清理过期/冲突；7 维复盘将机械坑转进仓内脚本 |
| `/handoff` | 跨会话交接单 | 写入 `%TEMP%`，带时间戳与状态漂移声明，只引路径不抄全文 |
| `/format` | 文档格式与规则拷问 | 首次产出交付文档落盘 `.agent/templates/doc-<类型>.md`；修订规则套用 `writing-for-agents` 标尺 |

### 自动纪律 / 原子层（6 个，可自动触发，也可手敲 `/<name>`）

| 技能 | 定位 | 关键特性 |
| :--- | :--- | :--- |
| `tdd` | 垂直切片红绿循环 | 测公共边界 seam；禁 mock 内部类与同义反复测试；重构挪到审查期 |
| `safety` | 后端 7 类高危防线 | 资金精度/并发锁/幂等/事务吞异常/状态机越权/脏数据兼容/对账异步 + 防松动底线 + 5 行业务仓红线模板 |
| `audit` | 双轴隔离审码 | `git status --porcelain` + 仓内脚本 + UTF-8 单行快扫 + 内置 `Grep(multiline)` 跨行空 catch + 双轴分栏 + Gemini 证伪 + 4 级归类 + `质疑表演` 熔断 |
| `diagnose` | 系统化根因排错 | 硬红循环 → 最小化 → 先亮 3–5 可证伪假设 → 性能基线分支 → 回归锁死（缺 seam 记为架构发现） |
| `data` | 查数分析 | 开工 3 行亮口径 + 8 条证据铁律 + 对话结论表 + 可重跑 SQL 落盘 |
| `research` | 只读深度调研 | `context: fork` 独立子代理；老代码 `git log`/调用链解释；三方文档锁版本查一手源 |

## 业务仓约定（可选，缺失不报错）

- `.agent/config.json`：读取 `base`、`test_cmd`、`quality_gate_cmd`
- `.agent/glossary.md`：项目领域术语表（含 `_Avoid_` 易混词，建议 ≤ 8 KB）
- `.agent/solutions/`：已实证踩坑案例库
- `.agent/specs/`：定稿与本地 TODO 上线清单（已 gitignore，不再建 `.log.md`）
- `.agent/templates/doc-<类型>.md`：首次拷问落盘的交付文档格式约定
- 第二顾问（可选）：`~/.claude/bin/README.md`（缺失时自动退化为单模型并注明）
