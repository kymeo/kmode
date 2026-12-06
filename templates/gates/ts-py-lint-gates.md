# TypeScript / Python 目标仓可执行门禁模板

> 原则：凡是能由类型检查器、Linter、架构边界规则 100% 拦截的问题，**一律接入 `.agent/profile.md` 的 `quality_gate_cmd`，删除对应提示词散文**。

## 1. 接入 `.agent/profile.md`
```markdown
# TypeScript 示例
- `quality_gate_cmd`: `pnpm tsc --noEmit && pnpm eslint --max-warnings=0 .`

# Python 示例
- `quality_gate_cmd`: `ruff check . && mypy src`
```

## 2. TypeScript 必开硬约束（替代散文）

| 常见废话提示词（直接删） | 替换为机械门禁规则 |
| :--- | :--- |
| “注意空值与隐式 any” | `tsconfig.json`: `"strict": true, "noUncheckedIndexedAccess": true` |
| “禁止未捕获 Promise / 吞异常” | ESLint `@typescript-eslint/no-floating-promises` + `no-empty` |
| “禁止跨模块乱引用/循环依赖” | `eslint-plugin-import` (`no-cycle` / `no-restricted-paths`) 或 `dependency-cruiser` |
| “禁止留 `console.log` 调试” | ESLint `no-console: ["error", { allow: ["warn", "error"] }]` |
| “测试禁止耦合或留 `.only`” | `eslint-plugin-vitest` / `jest`: `no-focused-tests`, `expect-expect` |

## 3. Python 必开硬约束（`pyproject.toml` 片段）
```toml
[tool.ruff.lint]
# E/F 基础错误, B 常见 Bug, S 安全(bandit), UP 语法, I 导入排序, T20 禁 print
select = ["E", "F", "B", "S", "UP", "I", "T20", "BLE"]
ignore = ["E501"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "T20"] # 测试允许 assert 与 print

[tool.mypy]
strict = true
warn_unreachable = true
```

| 常见废话提示词（直接删） | 替换为机械门禁规则 |
| :--- | :--- |
| “不要裸 `except:` 吞异常” | Ruff `E722` + `BLE001` + `S110`（`try-except-pass`） |
| “不要用字符串拼 SQL / `eval` / 硬编码密钥” | Ruff `S608`（SQL 拼接）、`S307`（eval）、`S105`（硬编码密码） |
| “禁止默认可变参数 `def f(x=[])`” | Ruff `B006` |
| “禁止跨层反向依赖” | `import-linter`（定义 `forbidden` / `layers` 契约） |
