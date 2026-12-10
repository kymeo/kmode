# 多宿主速查表（Claude Code / Codex CLI / Antigravity）

v5 所有技能正文均为**宿主中立语义**，不再做逐条术语翻译；三端差异全部收口在下表与 `scripts/cast.ps1` 内（2026-12-10 Windows 实测）。

| 维度 | Claude Code | Codex CLI | Antigravity（agy） |
| :--- | :--- | :--- | :--- |
| 调用语法 | `/<技能名>`（如 `/k-what`） | `$<技能名>`（如 `$k-what`） | `/<技能名>`（2026-12-10 实测手动调起正常） |
| 挂载方式 | Junction 至 `~/.claude/skills/` | Junction 至 `$CODEX_HOME/skills/` | `~/.gemini/config/skills.json` 登记 `skills/` |
| 0 自动技能控制 | `disable-model-invocation: true` | `agents/openai.yaml` 置 `false` | `disable-model-invocation: true` |
| 项目规则入口 | `CLAUDE.md`（可 `@AGENTS.md`） | `AGENTS.md` | `GEMINI.md` / `AGENTS.md` |
| 共享内核读取 | 绝对路径 `~/.agents/kmode/core/` | 同左 | 同左 |
| 外部顾问只读保证 | `claude -p --tools Read,Glob,Grep --strict-mcp-config`（实测零 MCP 写工具） | `--approve-for-me`（提示词只读 + 事后核 `git status` 与 `.k/` 哈希） | `--settings '{"permissions":{"allow":["read_file(*)"]}}'`（实测纯读无 shell；需跑命令时再加 `command(*)`） |

## 已知边界与降级

1. **禁止技能互调**：全转手动后，技能不通过宿主 Skill 工具互相调用；共享协议与 `/k` 路由一律直接读取 `~/.agents/kmode/core/*.md` 或 `~/.agents/kmode/skills/<名>/SKILL.md`。
2. **禁止自派递归**：`scripts/cast.ps1` 要求显式传入 `-CallerHost`，并在脚本内硬拒绝 `KMODE_DISPATCH_ACTIVE=1` 与同宿主自派。
3. **脚本受限降级**：Codex Windows 沙箱下跑 `pwsh` 脚本可能触发确认或失败；若无法执行 `scan.ps1` / `diff.ps1` / `cast.ps1`，按对应 `core/` 规则手工执行并在结论中注明降级。
4. **体检与重链**：随时运行 `pwsh -File "$HOME\.agents\kmode\install.ps1" -Check` 核验四端全局规则硬链接、三宿主挂载、`core/` 完整性与 CLI 可用性。
