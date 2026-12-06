# 项目工作流档案（.agent/profile.md）

> 通过 `python <KIT>/scripts/zkit.py init` 生成到 `.agent/profile.md`（自动写 `.git/info/exclude` 隔离，兼容 git worktree）。严禁填入明文密码或凭据。

## 1. 项目与目录约定
- `project_name`: <项目或业务线名称>
- `specs_dir`: `.agent/specs`
- `docs_req_dir`: `docs/requirements`
- `archive_dir`: `docs/archive`
- `query_log_dir`: `.agent/logs/queries`
- `merge_worktree_dir`: "" # 并行插单或合入共享分支用的隔离 worktree 目录，单线留空

## 2. 需求来源与拍板对象
- `prd_source`: <文档平台与需求读取方式>
- `biz_owner`: <产品或业务负责人角色>

## 3. 分支与合入规范
- `base_branches`: `main` # 多生产基线用逗号分隔，如 `release/app,release/admin`
- `branch_strategy`: `feature-per-task` # 可选：feature-per-task | window-integration（按生产基线 1 对 1 复用个人集成分支）
- `personal_prefix`: `feat/` # 个人或特性分支前缀（用于 govern 看板过滤同事分支）
- `shared_merge_rule`: <PR 审查 / 隔离 worktree cherry-pick / 合入前确认规则>

## 4. 开发、测试与门禁
- `test_cmd`: `<运行单元测试命令>`
- `quality_gate_cmd`: "" # 增量静态门禁（Checkstyle/ArchUnit/ESLint/Ruff），非空则强制执行
- `mandatory_tdd_paths`: `payment,billing,wallet,order,state,auth` # 命中则强制 TDD 且预检升为 HIGH

## 5. 提测、联调与发布核对
- `api_doc_handoff`: "" # 留空跳过；填写文档地址与交付格式则在 test 阶段条件触发
- `test_env`: <测试环境库/日志只读入口>
- `prod_readonly_env`: <生产环境库/配置/日志只读核对入口>
- `deploy_check_note`: <CI 构建确认与启动日志核对要求>

## 6. 外部协作插槽（可选，留空自动降级为独立只读子代理或主控自查）
- `advisor_cmd`: "" # 跨模型只读第二顾问命令（支持 {prompt} 占位）；留空跳过
- `worker_cmd`: "" # 独立成块后端/单测派单命令（支持 {prompt} {dir} {spec}）；留空自做
# 通用 CLI 示例（启用时去掉 # 并保留外层反引号）：
# - `advisor_cmd`: `gemini -p "{prompt}" --output-format text`
# - `worker_cmd`: `codex exec -C "{dir}" "{prompt}"`
