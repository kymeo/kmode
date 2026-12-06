---
name: test
description: 仅用户显式点名时使用。提测自测：合入测试分支、部署核对、自测、联调交付与冒烟留证。
disable-model-invocation: true
argument-hint: <定稿文件路径>
---

# 提测自测（Test）

先跑 `python <KIT>/scripts/zkit.py context` 并读定稿，确认首行状态为 `待提测`。

## 1. 合入测试分支
按 `shared_merge_rule`（可在 `merge_worktree_dir` 隔离 `cherry-pick`）将个人分支提交合入测试分支；推送前先向用户确认源分支与目标分支。确认远端未夹带无关提交。

## 2. 构建与部署核对
按 `deploy_check_note` 核对构建参数与分支，获确认后触发构建。完成后核对构建 commit 包含本次提交，并在 `test_env` 查启动日志确认新包启动无报错。

## 3. 清单自测
按定稿测试清单在 `test_env` 验证（接口、测试库、`traceId` 日志），每条留实测证据；造数或改临时配置须先确认，并在 `## Deltas` 登记备份锚点（Nacos 版本/原值）与清理 SQL。

## 4. 联调文档交付（条件触发）
若 `api_doc_handoff` 非空且本次有对外接口变更，自测通过后按该口径输出可转发前端/调用方的说明（文档链接、路径、增改字段、错误码与兼容说明）；否则跳过。

## 5. 冒烟测例与留痕
请用户提供冒烟表或截图，转为结构化测例（编号、步骤、预期）并报总数确认未漏行后再逐条执行。结果与证据追加写入定稿 `## Deltas`。失败项回个人分支按 [../build/SKILL.md](../build/SKILL.md) 修复重测；全通过后首行改 `状态：已提测 YYYY-MM-DD`，末尾附可复制新会话提示词（`/zengbh-mode <定稿路径>` + 下一步）。
