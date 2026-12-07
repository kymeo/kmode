# zengbh-mode v3

极简、确定性优先的个人 AI 后端研发工作流套件：单入口技能 + 单一零依赖门禁脚本 `gate.py`。

## 安装（Windows Junction）

将本仓库根直接挂到 Claude Code 技能目录（无需插件元数据）：

```powershell
New-Item -ItemType Junction -Path "$HOME\.claude\skills\zengbh-mode" -Target "<本仓库绝对路径>"
```

提交前检查（可选）：在业务仓 `.git/hooks/pre-commit` 里调用 `python <本仓库>/gate.py diff --workspace . --staged`，只扫暂存区新增行，命中静态告警退出 1。

## 日常用法（只需记住 1 个命令）

- `/zengbh-mode <需求链接/文档/描述>`：查现状、对齐阻塞项，生成 `.agent/specs/<任务>.md` 定稿。
- `/zengbh-mode quick <小改/热修>`：低危微改快车道（≤3 个非测试源码文件、无高危信号），免定稿但必过 `gate.py diff --quick`。
- `/zengbh-mode <定稿路径>` 或 `/zengbh-mode`：自动找活期定稿，按状态 `方案 → 开发 → 提测 → 上线` 推进下一步。
- `/zengbh-mode <报错现象/日志>`：按 `debug.md` 先建红循环再排错。
- `/zengbh-mode <查数问题>`：按 `data.md` 8 条证据铁律分析。

## 门禁脚本 `gate.py`

零依赖 Python 3.10+，退出码 `0` 通过、`1` 门禁失败、`2` 用法/环境错误，均支持 `--json`：

- `python gate.py spec <定稿或上线清单> [--workspace <仓>]`：结构、风险标签、未决词校验；状态为 `提测`/`上线` 时按行序末态校验 `.log.md` 中的 `Txx` 通过记录、证据锚点、`重测:` 作废与高危 `审查结论`；传 `--workspace` 时额外校验 `commit=<sha>` 之后源码是否发生变更（支持 `豁免重测:`）。
- `python gate.py diff --workspace <仓> [--base <基线>] [--spec <定稿>] [--quick]`：6 类新增行坏味道扫描、定稿越界检测（兼容 `变更 ... | 范围变更:`）、精准高危代码信号定档并联动 `quality_gate_cmd`；`--quick` 校验轻量热修准入（默认非测试源码 ≤3 且无高危，超限退出 1 提示升级）。
- `python gate.py parity --workspace <仓> --base <基线> --source <个人> --target <目标> [--test <测试>]`：基于 `git patch-id` 核对 cherry-pick 一致性并分拣提交。
- `python gate.py context --workspace <仓> [--max-glossary-kb 8] [--max-context-kb 12]`：校验 `.agent/glossary.md` 体积、`.agent/context/` 体积与顶部速览、`AGENTS.md` 双向引用对齐、明文凭据、`CONFLICT:` 未决冲突与残留 `.bak`。

## 项目配置（`.agent/config.json`，可选）

缺失时全部走默认值、不报错；worktree 缺失时自动回落主仓根（但不继承主仓 `base`）：

```json
{
  "base": "origin/dev",
  "test_cmd": "pwsh -File .agent/scripts/test-module.ps1 -Module <模块> -Tests <测试类>",
  "quality_gate_cmd": "python .agent/scripts/quality-gate.py --workspace ."
}
```

## 旧状态值兼容

`gate.py spec` 自动兼容 v2 状态行：`方案已定稿 → 方案`、`开发中 / 待提测 → 开发`、`已提测 / 待上线 → 提测`、`已上线 → 上线`。
