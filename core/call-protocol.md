# 统一派发与顾问协议

## 1. 何时出待派 TODO 清单
- 读 `.k/config.json` 的 `prefs.subagent_confirm`（默认 `all`）：
  - `all`：派任何子代理或外部顾问前，都先在正文出待派 TODO 清单。
  - `heavy_only`：外部顾问与重型多视角/写代码子代理必出清单；单次轻量内部只读翻码可按默认档位直跑。
- **同命令合并一次确认**：同一命令需派多个执行者时，合并成 1 张 TODO 清单一次拍板，绝不连弹多次打断心流。

## 2. 待派 TODO 清单格式（严守全局优雅版式）
- 每项写清：**为何要派 + 派去做什么任务**、**人类可读名称**（如 `Antigravity Gemini 4 Neon High`、`Claude Code Opus 5.5 High`、`Codex MiniMax M4 Medium`，禁写 `agy/gemini-4-neon` 缩写）、effort 选项与跳过项，并如实注明实际权限（技术只读 vs 提示词只读 + 事后核 `.k/` 哈希与 `git status`）。
- 样例（直接用正文列表，不放代码块）：
  1. **异构盲审 — `Claude Code Opus 5.5`**（为何派：命中资金高危需异构防盲区；任务：独立审查本次 diff 的资金精度与并发锁）
     - a. `High`（推荐，常规盲审性价比高）
     - b. `XHigh`（深度推演，耗时长、额度重）
     - c. 跳过
  回复样例：`1a`（回“是”按推荐派发）。

## 3. 模型映射与外部 CLI 执行
- 映射表优先读 `~/.agents/kmode/local/advisors.json`，缺失则回退 `~/.agents/kmode/defaults/advisors.json`，并按当前宿主自动反选异构模型防自派。
- 外部 CLI 一律通过 `pwsh -File "$HOME\.agents\kmode\scripts\cast.ps1"` 调用，**显式传 `-CallerHost <claude|codex|agy>`**、`-Advisor`、`-Effort`、`-Mode <readonly|write>`、`-BriefPath`、`-ProjectRoot`。
- 独立方案/审查/证伪任务严禁向顾问泄露主控草稿与倾向；**严禁把生产真实行数据写入 brief**。
- **脚本不可用降级**：若当前宿主沙箱无法执行 `cast.ps1`，改派本宿主干净只读子代理（或主会话顺序执行），并在汇报里注明降级原因。

## 4. 回收核实
- 核对 `cast.ps1` 返回的 `git_unchanged` 与 `k_dir_unchanged` 字段；任何外部发现须由主控亲手回读 `file:line` 核实；多方偏好意见单列交用户拍板。
