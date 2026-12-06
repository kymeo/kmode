<p align="center">
  <img src="./assets/readme/zh/hero.svg" width="100%" alt="zengbh-mode v2.0.0 — 确定性优先的 AI 工程工作流套件：10 个手动技能、4 个零依赖 Python 门禁脚本、运行时上下文缩减 61.6%" />
</p>

<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md">English</a>
  &nbsp;&nbsp;|&nbsp;&nbsp;
  <a href="#实测收益">实测收益</a> · <a href="#三层架构">三层架构</a> · <a href="#研发主线与技能">技能与门禁</a> · <a href="#快速上手">快速上手</a> · <a href="#本地验证">本地验证</a>
</p>

---

**zengbh-mode** 是一套面向 **Claude Code、Codex 与 Gemini CLI**（原生支持 Windows PowerShell 7 与 Unix）的**极简、确定性优先、纯手动触发** AI 工程工作流套件。核心信条只有一条：**能用代码、类型、Lint、单测或脚本 100% 拦住的，绝不写成自然语言。**

- **零误触发**：全部 10 个技能均设 `disable-model-invocation: true`，仅在你显式调用时按需加载单个阶段。
- **硬退出码门禁**：4 个零依赖 Python 3.10+ 标准库脚本负责初始化、上下文回溯、分区校验、预检分档与全局/仓内治理，以退出码阻断问题而非靠口头提醒。
- **零仓库污染**：`zkit.py init` 将 `.agent/` 幂等写入主仓 `.git/info/exclude`，天然覆盖所有 `git worktree`，绝不改动团队 `.gitignore`。

## 实测收益

<p align="center">
  <img src="./assets/readme/zh/proof.svg" width="100%" alt="v1.0.0 与 v2.0.0 运行时上下文实测对比：16 个活跃文件从 73,783 B 降至 28,299 B，缩减 61.6%，单阶段平均载入 1,909 B" />
</p>

按 LF 归一化 UTF-8 字节统计（由 `scripts/lint_kit.py` 在 Ubuntu 与 Windows 双端 CI 强制卡控）：

- **全量活跃文件缩减 61.6%**：`skills/ + references/` 从 v1 的 `73,783 B`（13 个技能）降至 `28,299 B`（10 个 `SKILL.md` 占 `19,092 B` + 2 份模板 `1,744 B` + 4 份按需参考 `7,463 B`）。
- **单阶段平均仅 `1,909 B`**：一次调用只读单个匹配技能（仅占 v1 全量的 `2.6%`）；并发锁、幂等、事务、TDD 等重规则全部下沉到 `references/` 按条件加载。
- **4 个脚本 `0 B` 上下文税**：`zkit.py`、`review_preflight.py`、`audit_workspace.py`、`lint_kit.py` 全部在终端执行，自带 24 项标准库单元测试。

## 三层架构

<p align="center">
  <img src="./assets/readme/zh/architecture.svg" width="100%" alt="三层解耦架构（全局沟通层、项目私有层、通用技能门禁层）与双出口纠偏飞轮（优先转单测与 Lint，兜底写 glossary.md）" />
</p>

| 层级 | 位置 | 职责边界 | 模板 |
| :--- | :--- | :--- | :--- |
| **01 · 全局沟通层** | 用户全局 `CLAUDE.md` / `GEMINI.md` / `AGENTS.md` | 仅管说话与排版（建议 `≤ 1.6 KB`），禁入流程与脚本 | [global-style.example.md](templates/global-style.example.md) |
| **02 · 项目私有层** | `<repo>/.agent/{profile,glossary,inbox}.md` | 环境插槽、隐性业务口径（`≤ 8 KB`，`context` 自动内联有效条目）、中途纠偏暂存 | [project-profile.example.md](templates/project-profile.example.md)、[glossary.example.md](templates/glossary.example.md) |
| **03 · 通用技能与门禁** | `zengbh-mode`（本仓库） | 10 个按需技能 + 4 份 `references/` + 4 个零依赖 Python 脚本 | [java-archunit-checkstyle.md](templates/gates/java-archunit-checkstyle.md)、[ts-py-lint-gates.md](templates/gates/ts-py-lint-gates.md) |

> **人机双格式分流**：给 AI 接力的定稿采用极简 KV + 路径锚点 + Append-Only `## Deltas`；高危方案、状态流转或复杂复盘可按需基于 [report-viewer.template.html](templates/report-viewer.template.html)（`≤ 2 KB`，内联 SVG，零 JS）生成离线单文件 HTML 评审页。

## 研发主线与技能

<p align="center">
  <img src="./assets/readme/zh/workflow.svg" width="100%" alt="状态驱动研发主线：总路由 /zengbh-mode 按定稿首行状态按需加载 plan、build、review、test、release 或独立技能 debug、data、meta、govern" />
</p>

### 10 个手动技能

| 技能 | 定位 | 核心职责 |
| :--- | :--- | :--- |
| `/zengbh-mode` | 总路由 | 运行 `zkit.py context` 读定稿状态行或入参，仅加载 1 个匹配子技能 |
| `/zengbh-mode:plan` | 方案设计 | 查事实、阻塞过滤对齐、产定稿并分区校验，高危按需出离线 SVG HTML |
| `/zengbh-mode:build` | 编码实现 | 按 `branch_strategy` 建分支，命中 `mandatory_tdd_paths` 垂直切片 TDD，跑测与门禁 |
| `/zengbh-mode:review` | 代码审查 | 必跑 `review_preflight.py --strict` 硬扫分档，`HIGH` 档按需读高危反例清单 |
| `/zengbh-mode:test` | 提测自测 | 隔离合入测试分支、核对构建与启动日志、条件交付 `api_doc_handoff`、冒烟写入 `## Deltas` |
| `/zengbh-mode:release` | 上线发布 | 合入需求分支、分拣差异提交、核对生产只读现状出清单（全区零待定校验）、上线后验收 |
| `/zengbh-mode:debug` | 根因排错 | 脱敏先行、无稳定红循环禁改源码、3–5 可证伪假设、回归锁死 |
| `/zengbh-mode:data` | 可选技能 | 数据分析、留存与收入测算的 8 条证据与口径铁律 |
| `/zengbh-mode:meta` | 双出口沉淀 | 消费 `.agent/inbox.md`，优先转单测/Lint 门禁（`0 B` 税），其次先减后加写 `glossary.md` |
| `/zengbh-mode:govern` | 仓库治理 | 只读巡检（`--scope all\|global\|docs\|board`）：三端全局风格与挂载（改前强制备份）、`.agent/` 隔离、L0–L3 文档与分支看板 |

### 4 个零依赖脚本

| 脚本 | 职责与关键机制 |
| :--- | :--- |
| `scripts/zkit.py` | `init`（初始化 `.agent/` 并幂等写 `.git/info/exclude`）、`context`（worktree 回溯主仓 + 自动内联非模板 `glossary.md`）、`validate`（核心区禁待定，放行 `## 非阻塞待确认` 与行内代码 `` `TODO` ``，仅顶层改动项要求风险标签） |
| `scripts/review_preflight.py` | 基于 `git merge-base` 的真实分叉点对比、`## 改动清单` + `## Deltas` 越界校验、读 `mandatory_tdd_paths` 唯一分档，以及 5 类增量静态扫描（`[DEBUG-`、MyBatis `${}` 豁免 SQL `--` 注释、硬编码密钥、跨行空 `catch`/`except: pass`、多语言词边界浮点金额） |
| `scripts/audit_workspace.py` | `--scope global`（非 Git 目录可用：查三端全局风格 `≤ 1.6 KB`、流程越界与重复/v1/错链挂载）+ 私有层健康 + L0–L3 文档体检（跳过上线清单、允许 `GEMINI.md`）+ 个人分支/worktree 看板（区分空分支与真实已合入分支） |
| `scripts/lint_kit.py` | 本仓 CI 自检：4 脚本上限、LF 归一化字节预算、必备文件、禁词与本机路径泄漏、死链、10 技能 frontmatter 与 profile 配置键一致性 |

## 快速上手

### 1. 安装套件

- **Claude Code（Marketplace）**：
  ```bash
  /plugin marketplace add zeng-bohan/zengbh-mode
  /plugin install zengbh-mode@zengbh-mode
  ```
- **Claude Code（本地完整目录调试，推荐二次定制）**：
  ```powershell
  git clone https://github.com/zeng-bohan/zengbh-mode.git "<KIT>"
  claude --plugin-dir "<KIT>"
  ```
- **Codex / Gemini CLI（完整克隆，按绝对路径调用）**：
  克隆完整 `<KIT>` 仓库后，在提示词中按绝对路径读取 `<KIT>/skills/zengbh-mode/SKILL.md`（或 `<KIT>/skills/<阶段>/SKILL.md`）。

> 切勿只把 `skills/zengbh-mode` 单独软链到宿主 skills 目录，否则会破坏 `../plan`、`../../references` 与 `<KIT>` 解析；终端执行脚本时 `<KIT>` 须为套件根目录绝对路径（或 `${CLAUDE_PLUGIN_ROOT}`）。

### 2. 初始化目标业务仓并运行首次路由

```powershell
# 1) 在业务仓主目录生成 .agent/ 并幂等写入 .git/info/exclude
python "<KIT>/scripts/zkit.py" init --workspace "<业务仓路径>"

# 2) 可选：巡检本机三端全局风格文件与套件挂载（无需 Git 仓）
python "<KIT>/scripts/audit_workspace.py" --scope global
```

按需填写 `.agent/profile.md`（可选插槽：`advisor_cmd`、`worker_cmd`、`quality_gate_cmd`、`api_doc_handoff`、`branch_strategy`），随后在对话中输入 `/zengbh-mode <需求或定稿路径>` 即可开工。

> **v1 向下兼容**：若仓库仍使用旧文件名 `.agent/zengbh-profile.md`，`zkit.py`、`review_preflight.py` 与 `audit_workspace.py` 会自动兼容读取并输出迁移提示，不会私自覆盖。

## 本地验证

```powershell
python -B scripts/lint_kit.py
python -B -m unittest discover -s tests -v
```

<details>
<summary>展开：MVP 消融实验基线（避免“规则安慰剂”）</summary>

在干净 Git Commit 上用独立 Worktree 跑三组盲测（每组 × 4 个后端任务 × 3 次复现，取中位数）：

- **Group A**：全局风格 + 完整 `zengbh-mode`（10 技能 + 4 参考 + 4 脚本）
- **Group B**：全局风格 + 仅 [alignment-protocol.md](references/alignment-protocol.md)
- **Group C**：仅全局风格（0 技能、0 协议、0 脚本）

**预注册淘汰线**：① `Median(A) - Median(C) ≥ +12` 且 `Median(A) - Median(B) ≥ +6`（满分 100：客观产出/隐藏单测 60 + 对齐体感 40）；② 任意文档在目标场景连续 3 次未被读取即删除；③ 复现 ≥ 2 次的共性失败必须转为脚本/Lint/单测，禁止补写散文。

</details>

---

维护与编写规范见 [docs/authoring-guide.md](docs/authoring-guide.md) · 许可证与第三方归属见 [LICENSE](LICENSE) 与 [NOTICE](NOTICE)。
