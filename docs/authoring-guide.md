# zengbh-mode 维护与编写规范

> 本文件仅供本仓库维护者阅读，不挂为业务 Skill（零运行时上下文税）。所有可机械校验的规范已由 `scripts/lint_kit.py` 强制执行。

## 1. 信息层级与按需披露
- **常驻极简**：全局风格层（`templates/global-style.example.md`）只管说话与排版，禁入工作流与技术八股。
- **外层步骤**：`skills/*/SKILL.md` 只写主线有序步骤与可核验完成标准，保留完整顺畅的中文句子骨架，不压成难懂的电报半截话。
- **内层细则**：只在部分分支触发的高危规则（并发锁、幂等、事务、TDD、深模块）一律下沉到 `references/`，通过明确触发条件的相对链接按需加载。
- **代码优先**：凡是脚本、正则、单测或 Lint 能 100% 拦住的规则，直接写进 `scripts/` 或目标仓门禁模板，删除对应自然语言警告。

## 2. 写法纪律
- **正向指令优先**：直接写“做什么”，减少纯否定句；只有硬红线才写禁止，并配正向替代动作。
- **可核验完成标准**：每步结尾写明客观完成条件（如命令退出码、文件校验通过、实测输出），禁止“理解充分”“注意边界”等虚词。
- **单源真理**：同一概念、路径或配置键只在一处定义。新增 profile 配置键必须同步写入 `templates/project-profile.example.md`，否则 `lint_kit.py` 报错。
- **先删后加**：删除模型默认已遵守的常识（no-op）和过时说明；若某文件在真实消融任务中连续 3 次未被读取，直接删除或合并。

## 3. 仓内硬门禁（提交前必跑）
```powershell
python scripts/lint_kit.py
python -m unittest discover -s tests -v
```
- **技能数**：严格保持 10 个核心 Skill（含可选数据分析技能 `data`），全部配置 `disable-model-invocation: true`。
- **脚本数**：全仓可执行脚本严格 ≤ 4 个（`zkit.py`、`review_preflight.py`、`audit_workspace.py`、`lint_kit.py`），仅依赖 Python 3.10+ 标准库，兼顾 Windows PowerShell 7 与 Unix。
- **脚本路径规范**：Markdown 跳转用相对路径；终端执行统一写 `python <KIT>/scripts/...`，`<KIT>` 由本 `SKILL.md` 向上两级或 `${CLAUDE_PLUGIN_ROOT}` 解析为绝对路径，禁在业务仓执行相对路径脚本。
- **字节预算**：受控文件须低于 `BYTE_BUDGETS` 上限，禁现私有脚本名与本机绝对路径。
