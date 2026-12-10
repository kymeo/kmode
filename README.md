# kmode v5

面向个人后端研发的极简多宿主 AI 工程套件，统一支持 **Claude Code**、**Codex CLI** 与 **Antigravity（agy）**。

- **0 常驻自动技能**：全部 17 个 `k-*` 命令仅手动触发，零常驻描述预算消耗，敲 `/k` 自动聚类补全且永不与宿主内置命令撞名。
- **三层极简架构**：17 个宿主中立短技能（总计 ~27.5 KB）+ 隐藏共享内核 `core/` + 4 个确定性薄 `pwsh` 脚本（`scan.ps1`、`cast.ps1`、`diff.ps1`、`migrate-agent-to-k.ps1`）。
- **人机界面分离**：对话窗口 100% 面向人类阅读；仓库内 `.k/` 目录全部面向 AI（高密度契约、台账、术语与踩坑记忆），团队仓写进 `.git/info/exclude` 零污染。
- **隐私与公开仓隔离**：公开仓只放脱敏默认值与骨架，个人与公司私有覆盖放进已 gitignore 的 `local/` 目录。

## 安装与体检

```powershell
# 三宿主一键安装（同时自动清理 v4 旧链接）
pwsh -File .\install.ps1 -Tool all

# 一键体检（四端全局规则硬链接、三宿主挂载、core 路径与 CLI 可用性）
pwsh -File .\install.ps1 -Check

# 新机首次初始化全局规则模板与四端硬链接（已有不覆盖）
pwsh -File .\install.ps1 -InitRules

# 预演 / 卸载
pwsh -File .\install.ps1 -Tool all -WhatIf
pwsh -File .\install.ps1 -Tool all -Uninstall
```

## 17 个命令一览

| 板块 | 命令 | 职责 |
| :--- | :--- | :--- |
| 总控与建场 | `/k` · `/k-setup` · `/k-call` | 总控路由 · 项目建场与人机分工对齐 · 手动呼叫顾问与子代理 |
| 交付主线 | `/k-idea` · `/k-plan` · `/k-build` · `/k-check` · `/k-test` · `/k-ship` · `/k-save` | 聊想法 → 契约定稿与原型 → 红绿施工 → 实证审码 → 发测实测 → 发生产归档 → 跨窗交接 |
| 日常查修 | `/k-what` · `/k-fix` · `/k-data` | 综合速懂（源码+运行态双线）· 根因排错 · 查数对账 |
| 进攻治理 | `/k-zoom` · `/k-cut` · `/k-max` · `/k-learn` | 扩词升维 · 安全重构清债 · 基准极限压榨 · 复盘下沉与规则清债 |

## 项目 `.k/` 目录约定（写给 AI 看）

```text
.k/
├── config.json              # 主分支、测试与单测选择命令、人机分工与 MCP 环境坐标
├── glossary.md              # 领域术语表（≤ 8 KB）
├── active/<任务>/           # 活期任务：plan.md / ops.log / test.md / ship.md / handoff.md
├── archive/                 # 上线完结归档目录
├── lore/                    # 已实证踩坑笔记（≤ 25 行/篇）
└── templates/               # 交付格式模板
```

三宿主差异与实测边界见 [ADAPTERS.md](./ADAPTERS.md)。
