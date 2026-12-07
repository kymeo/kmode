<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="zengbh-mode v3 — 极简、确定性优先的个人 AI 后端研发工作流套件，单入口技能配合零依赖门禁脚本 gate.py。">
</p>

<p align="center">
  <a href="#工作流与入参分流">工作流</a> ·
  <a href="#门禁脚本-gatepy">门禁脚本</a> ·
  <a href="#安装与配置">安装与配置</a> ·
  <a href="#套件结构">套件结构</a> ·
  <a href="./SKILL.md">SKILL.md</a>
</p>

> **zengbh-mode v3** 是一套极简、确定性优先的个人 AI 后端研发工作流套件：用 **单入口技能（`SKILL.md`）** 收敛日常研发动作，用 **零依赖门禁脚本（`gate.py`）** 把定稿、越界检查、实测证据、分支补丁一致性与知识库健康度锁死在可验证的退出码里。

<p align="center">
  <img src="./assets/readme/workflow.svg" width="100%" alt="zengbh-mode 双通道工作流：从统一入口 /zengbh-mode 分流到标准定稿状态机（方案、开发、提测、上线）以及 quick 快车道、debug.md 排错、data.md 查数与 context 知识层治理。">
</p>

---

<a id="工作流与入参分流"></a>
<p align="center">
  <img src="./assets/readme/section-workflow.svg" width="100%" alt="01 只需记住 1 个入口：/zengbh-mode">
</p>

所有研发任务统一通过 `/zengbh-mode` 进入，按入参自动分流：

| 调用方式 | 适用场景 | 执行路径与门禁 |
| --- | --- | --- |
| `/zengbh-mode <需求链接/文档/描述>` | 新需求调研与方案定稿 | 只读查现状、对齐阻塞项，生成 `.agent/specs/<任务>.md` 并通过 `gate.py spec` |
| `/zengbh-mode quick <小改/热修>` | 低危微改快车道 | 不改库表/配置/对外契约且非测试源码 ≤3 个文件；免定稿，必过 `gate.py diff --quick`（超限自动升级标准流） |
| `/zengbh-mode <定稿路径>` 或 `/zengbh-mode` | 推进已有任务 | 自动定位活期定稿，按状态机 `方案 → 开发 → 提测 → 上线` 推进下一步 |
| `/zengbh-mode <报错现象/日志>` | 线上/测试故障排查 | 按 [debug.md](./debug.md) 先建红循环再排错，过程对 `.agent/` 默认只读 |
| `/zengbh-mode <查数问题>` | 业务数据核查与分析 | 按 [data.md](./data.md) 8 条证据铁律分析，未实证推断不落盘 |

### 关键工程约束

- **过程留痕不污染定稿**：流水记录追加写 `<定稿>.log.md`，日常默认不读；中途需求变更直接原位更新定稿，并在 `.log.md` 追加 `变更 YYYY-MM-DD: <内容> | 重测: Txx | 范围变更: <文件>`，旧通过记录自动作废。
- **格式与规则先拷问**：交付文档缺失 `.agent/templates/doc-<类型>.md`，或新建/修订 `CLAUDE.md`、`AGENTS.md` 时，先按 [format-interview.md](./format-interview.md) 拷问定型再落盘复用。
- **高危动作先确认**：推共享/测试分支、改配置、触发构建或动测试数据前，先列清目标、变更与回滚锚点获确认。
- **会话交接可续跑**：每次收尾附一行可复制命令 `/zengbh-mode <定稿路径>`。

---

<a id="门禁脚本-gatepy"></a>
<p align="center">
  <img src="./assets/readme/section-gates.svg" width="100%" alt="02 统一门禁脚本 gate.py">
</p>

`gate.py` 基于 **零依赖 Python 3.10+**，所有子命令均支持 `--json` 输出，统一退出码约定：

- `0` — 门禁通过
- `1` — 门禁失败（阻断进入下一阶段）
- `2` — 用法或环境错误

| 子命令 | 核心校验内容 | 典型调用 |
| --- | --- | --- |
| `spec` | 校验定稿/上线清单的结构、风险标签与未决词；状态为 `提测`/`上线` 时按行序末态核验 `.log.md` 中的 `Txx` 通过记录、证据锚点、`重测:` 作废与高危 `审查结论`；传 `--workspace` 时额外校验 `commit=<sha>` 之后源码是否发生漂移（支持 `豁免重测:`） | `python gate.py spec <定稿或清单> [--workspace <仓>]` |
| `diff` | 6 类新增行坏味道扫描、定稿越界检测（兼容 `变更 ... \| 范围变更:`）、精准高危代码信号定档并联动 `quality_gate_cmd`；`--quick` 校验轻量热修准入；`--staged` 支持 `pre-commit` 只扫暂存区 | `python gate.py diff --workspace <仓> [--base <基线>] [--spec <定稿>] [--quick]` |
| `parity` | 基于 `git patch-id` 核对个人分支、测试分支与发布分支之间的 cherry-pick 一致性并自动分拣提交 | `python gate.py parity --workspace <仓> --base <基线> --source <个人> --target <目标> [--test <测试>]` |
| `context` | 校验 `.agent/glossary.md` 与 `.agent/context/` 体积与顶部速览、`AGENTS.md` 双向引用对齐、明文凭据、`CONFLICT:` 未决冲突与残留 `.bak` 文件 | `python gate.py context --workspace <仓> [--max-glossary-kb 8] [--max-context-kb 12]` |

> **旧状态值兼容**：`gate.py spec` 自动兼容 v2 状态行：`方案已定稿 → 方案`、`开发中 / 待提测 → 开发`、`已提测 / 待上线 → 提测`、`已上线 → 上线`。

---

<a id="安装与配置"></a>
<p align="center">
  <img src="./assets/readme/section-setup.svg" width="100%" alt="03 安装、配置与目录速览">
</p>

### 1. 挂载技能（Windows Junction）

将本仓库根目录直接挂载到 Claude Code 技能目录（无需额外插件元数据）：

```powershell
New-Item -ItemType Junction -Path "$HOME\.claude\skills\zengbh-mode" -Target "<本仓库绝对路径>"
```

### 2. 提交前静态门禁（可选）

在业务仓库 `.git/hooks/pre-commit` 中加入以下命令，只扫描暂存区新增行，命中静态告警退出 `1`：

```bash
python <本仓库>/gate.py diff --workspace . --staged
```

### 3. 项目级配置（`.agent/config.json`，可选）

缺失时全部走默认值、不报错；worktree 缺失时自动回落主仓根（但不继承主仓 `base`）：

```json
{
  "base": "origin/dev",
  "test_cmd": "pwsh -File .agent/scripts/test-module.ps1 -Module <模块> -Tests <测试类>",
  "quality_gate_cmd": "python .agent/scripts/quality-gate.py --workspace ."
}
```

<a id="套件结构"></a>
### 4. 套件结构

| 文件 | 职责 |
| --- | --- |
| [SKILL.md](./SKILL.md) | 单入口技能主规范：入参分流、定稿流程、四态推进与收尾铁律 |
| [gate.py](./gate.py) | 零依赖 Python 3.10+ 统一门禁引擎（`spec` / `diff` / `parity` / `context`） |
| [spec-template.md](./spec-template.md) | 需求定稿标准模板 |
| [review.md](./review.md) | 分档审码与深度审查证伪规范 |
| [debug.md](./debug.md) | 红循环排错规范 |
| [data.md](./data.md) | 查数与数据分析 8 条证据铁律 |
| [format-interview.md](./format-interview.md) | 交付文档与规则文件的格式拷问机制 |
| `tests/` | `gate.py` 自动化测试套件 |

---

## License

详见 [LICENSE](./LICENSE) 与 [NOTICE](./NOTICE)。
