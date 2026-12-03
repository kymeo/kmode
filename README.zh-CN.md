<p align="center">
  <img src="assets/readme/zh/hero.gif" alt="zengbh-mode — 面向 Claude Code 与 Antigravity 的手动触发、项目解耦工程工作流插件" width="100%" />
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#三层解耦架构">架构设计</a> · <a href="#工作流全景">工作流全景</a> · <a href="#快速上手">快速上手</a> · <a href="#技能清单">技能清单</a>
</p>

---

**zengbh-mode** 是一套面向 **Claude Code**（同时通过文件路由兼容 **Antigravity**）的纯手动触发、项目解耦工程工作流插件。它用 **13 个按需加载的阶段技能**替代臃肿的常驻提示词，让个人习惯、私有仓库环境与通用研发标准彻底解耦。

- **零意外自动触发** — 所有技能默认配置 `disable-model-invocation: true`，绝不乱触发，也不占日常上下文。
- **按状态自动路由** — 只需调用 `/zengbh-mode <定稿或任务>`，路由器自动读取定稿状态行，仅加载当前阶段所需的单个 `SKILL.md`。
- **安全开源复用** — 业务仓库的分支规范、CI/CD、数据库等私有事实全部留在各自仓库的 `.agent/zengbh-profile.md`，不混入插件本体。

## 三层解耦架构

<p align="center">
  <img src="assets/readme/zh/architecture.svg" alt="三层严格解耦架构：全局规则、项目档案与可移植技能套件" width="100%" />
</p>

| 层级 | 文件位置 | 职责边界 | 作用范围 |
| --- | --- | --- | --- |
| **01 · 全局规则** | `CLAUDE.md` / `GEMINI.md` | 角色定位、沟通风格、跨项目通用安全红线 | 个人全局 |
| **02 · 项目档案** | `<repo>/.agent/zengbh-profile.md` | 分支约定、CI/CD、数据库与环境事实（自动兼容 git worktree） | 各业务仓私有 |
| **03 · 可移植技能套件** | `zengbh-mode`（本仓库） | 100% 通用研发阶段流程与质量标准 | 可安全开源复用 |

## 工作流全景

<p align="center">
  <img src="assets/readme/zh/workflow.svg" alt="13 个阶段技能：主干交付流、专项支持模块与工程方法论底座" width="100%" />
</p>

### 双入口调用模式

1. **单一总入口（推荐）** — `/zengbh-mode <定稿路径或任务>`
   自动识别入参或定稿第 1 行状态（`方案已定稿` → `开发中` → `待提测` → `已提测` → `待上线` → `已上线`），按需读取对应子技能，不预载无关正文。
2. **直达阶段命令** — `/zengbh-mode:<阶段名>`
   明确目标时直接进入指定阶段，零路由开销。

## 快速上手

### 1. 安装插件

**方式一：Marketplace 安装（推荐日常使用）**

```bash
/plugin marketplace add zeng-bohan/zengbh-mode
/plugin install zengbh-mode@zengbh-mode
```

**方式二：本地软链热更新（推荐个人维护与二次定制）**

将本仓库链接到 `~/.claude/skills/zengbh-mode`，修改任意 `SKILL.md` 立即生效：

```powershell
# Windows (PowerShell)
New-Item -ItemType Junction -Path "$env:USERPROFILE\.claude\skills\zengbh-mode" -Target "path\to\zengbh-mode"
```

```bash
# macOS / Linux
ln -s /path/to/zengbh-mode ~/.claude/skills/zengbh-mode
```

### 2. 初始化业务仓项目档案

将 [`docs/project-profile.example.md`](docs/project-profile.example.md) 复制到你的业务仓库中：

```bash
mkdir -p .agent
cp path/to/zengbh-mode/docs/project-profile.example.md .agent/zengbh-profile.md
```

按实际项目补充主干/测试分支、测试命令和环境信息。在独立 git worktree 中运行时，`zengbh-mode` 会自动回溯主仓根目录读取 `.agent/zengbh-profile.md`。

## 技能清单

### 主干交付流

| 命令 | 阶段 | 核心职责 |
| --- | --- | --- |
| `/zengbh-mode:plan` | 方案设计 | 读需求、对照现状、拷问边界，产出可直接执行的九段式定稿并合并第二顾问意见 |
| `/zengbh-mode:build` | 编码实现 | 按定稿开分支、分级 TDD 实现、跑测、多维自查与第二顾问审码、推送个人分支 |
| `/zengbh-mode:test` | 提测自测 | 合入测试分支、部署核对、清单自测、按项目档案触发联调接口文档交付（`api_doc_handoff`）与冒烟留证 |
| `/zengbh-mode:release` | 上线发布 | 合入需求分支、分拣差异提交、输出上线与回滚清单、上线后只读验收 |

### 专项支持模块

| 命令 | 场景 | 核心职责 |
| --- | --- | --- |
| `/zengbh-mode:review` | 代码审查 | 零配置预检（`review_preflight.py`）+ 证据驱动的审码与挡上线核验（主控自查与第二顾问共用） |
| `/zengbh-mode:debug` | 排错定位 | 系统化根因排错循环：复现、假设验证、根因定位，拒绝表面补丁 |
| `/zengbh-mode:data` | 数据分析 | 比例、留存、挽回率、收入测算与正式汇报的 8 条证据与口径铁律 |
| `/zengbh-mode:retro` | 复盘沉淀 | 复杂需求或疑难排错后提炼踩坑根因，经确认后归档到对应项目上下文 |
| `/zengbh-mode:govern` | 仓库治理 | 巡检工作区卫生、四层文档生命周期与 Agent 规则漂移（`audit_workspace.py`） |

### 工程方法论底座

| 命令 | 主题 | 核心职责 |
| --- | --- | --- |
| `/zengbh-mode:grill` | 方案拷问 | 沿决策树逐轮追问方案与边界，直到消除隐含假设 |
| `/zengbh-mode:design` | 边界设计 | 深模块、seam 与可测性设计词汇表（含 `DEEPENING.md`、`DESIGN-IT-TWICE.md`） |
| `/zengbh-mode:tdd` | 测试驱动 | 垂直切片红-绿循环，面向公共 seam 测试而非耦合内部实现 |
| `/zengbh-mode:agent-docs` | 技能编写 | 编写与精简面向 AI Agent 的规则、`SKILL.md` 与上下文文档 |

## 许可证

MIT。第三方归属与致谢见 [`LICENSE`](LICENSE) 与 [`NOTICE`](NOTICE)。
<sub>Hero 静态 SVG 源文件保留在 <a href="assets/readme/zh/hero.svg">assets/readme/zh/hero.svg</a>。</sub>
