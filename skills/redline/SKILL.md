---
name: redline
description: Java 与后端 7 类高危反例与防松动硬防线（资金精度、并发锁、幂等重试、事务吞异常、状态机越权、脏数据兼容、对账异步）。设计、编写或审查涉及金额计费、锁、事务、回调、鉴权、DDL 或批处理的代码时使用。
---

# redline — 后端 7 类高危反例与防松动底线

本技能提供**全量后端硬防线**，供 `/spec`、`/build` 与 `audit` 显式核对，也在日常修改高危代码时兜底。

## 1. 7 类后端致命反例与硬防线

| 高危域 | 致命反例（命中即挡上线） | 必须满足的硬防线 |
| :--- | :--- | :--- |
| **1. 资金 / 积分精度** | `float`/`double` 算金额；先 `SELECT` 再 `UPDATE balance=新值` 致并发超扣；退款未累计已退额致超退；分摊未吸收尾差。 | 用最小货币整数或 `BigDecimal`（显式舍入模式）；扣减用原子更新 `WHERE id=? AND balance>=?` 并校验 `affected_rows == 1`；退款校验 `已退 + 本次 <= 实付`；末笔或前 N 笔吸收尾差。 |
| **2. 并发锁与竞态** | 无唯一索引仅靠“先查再插”防重；分布式锁未验归属致超时误删他人锁；`@Transactional` 内加锁致未提交先放锁读旧快照。 | 唯一性由库表唯一索引兜底；分布式锁 Lua 原子校验归属释放且**锁包在事务外层**；核心扣减不靠缓存判重；防无索引范围锁死锁。 |
| **3. 幂等与重试** | 回调/MQ/建单仅靠内存 Set 或短 TTL Redis 判重；命中幂等抛 500 致上游重试或重复扣款/发信；唯一键冲突未区分幂等与真故障。 | 用业务幂等键建持久化唯一索引；重复请求返回与首次一致结果且无二次外部副作用；下游超时走查单对账，禁止盲目重扣。 |
| **4. 事务与吞异常** | 事务内调外部 HTTP/RPC 或发 MQ；`try-catch` 吞异常仅打日志致事务静默提交；同类自调用或非 `public` 绕过代理致事务失效；大批量单事务锁表。 | 外部 IO 移出事务，MQ 用事务后回调或本地消息表；异常明确回滚或补偿；大批量分批提交；核查受检异常回滚范围（Spring 默认仅回滚 `RuntimeException`）。 |
| **5. 状态机与越权** | `UPDATE t SET status=? WHERE id=?` 未带前置状态；终态被并发逆转；仅凭入参 `orderId`/`userId` 读写未校登录主体归属；异步线程读 `ThreadLocal` 上下文丢租户/用户。 | 状态流转条件更新 `WHERE id=? AND status IN (合法前置态)` 并断言 `affected_rows == 1`；终态严禁回退；写与敏感读接口强校验资源归属；异步线程显式传参。 |
| **6. 脏数据与兼容** | 新增 `NOT NULL` 无默认值列致老节点报错；改字段类型/枚举致老端崩溃；`NULL` 参与 `!=`/`NOT IN`/`COUNT(col)` 漏算；`IN ()` 空集合报错；大表同步 DDL 锁表；DTO/VO 敏感字段被 `toString` 打进日志。 | 先加可空或带默认值列、后发代码、再清旧列；SQL 空集合提前短路，显式处理 `COALESCE`/`IS NULL`；确认大表在线 DDL 锁影响；敏感字段加 `@ToString.Exclude` 或脱敏。 |
| **7. 对账与异步一致** | 汇总与流水混用下单/支付时间或跨时区切日错位；补偿任务边查边改还用 `LIMIT offset` 漏行；消费端无死信告警与可重跑补偿。 | 统一时间锚点与时区；扫描用主键游标（`id > last_id ORDER BY id LIMIT N`）替代 offset；异步任务具备可重放幂等与告警可观测性。 |

## 2. 防门禁与测试松动底线（绝不走捷径变绿）

1. **不删/跳测试**：不删除已有测试文件，不新增 `@Disabled`、`@Ignore`、`@pytest.mark.skip`、`.skip`/`.todo`/`xit`。
2. **不抽空断言**：不删减已有测试中的核心 `assert*` / `verify` / `expect` 来掩盖失败。
3. **不裸压制检查**：禁止新增全局/裸压制（`@SuppressWarnings("all")`、`NOSONAR`、`CHECKSTYLE:OFF`、`@ts-ignore`、`eslint-disable`、`# noqa`、`# type: ignore`、`nosemgrep`、`gitleaks:allow`、`# nosec`、`pragma: no cover`、`istanbul ignore`）；确需收敛压制时必须指定具体规则码并附行内原因。
4. **不留未实现桩**：不在生产路径留 `TODO` 占位、`UnsupportedOperationException("TODO")`、`NotImplementedError` 或空 `catch {}`。
5. **不静默改弱防线**：不为了通过检查而擅自修改 `.agent/config.json`、`.agent/scripts/quality-gate.py` 或删掉既有 `@Transactional`/锁/鉴权注解；确需调整必须显式说明并获确认。

## 3. 业务仓 5 行常驻红线（与上表一一对应，供 `/retro` 同步参考）

为防止日常不敲命令、自动技能未命中时漏掉底线，推荐在各后端业务仓常驻规则（`AGENTS.md`，若 `AGENTS.md` 被团队仓跟踪则写入私有 `CLAUDE.md`）保留以下 5 行：

```markdown
- 资金/积分用整数或 BigDecimal（显式舍入），扣减/退款/状态流转一律条件原子更新并校验 `affected_rows == 1`（禁先查后改）。
- 防重与幂等以库表唯一索引兜底；分布式锁须 Lua 校验归属释放且**锁包在事务外层**。
- 事务须 `public` 且无同类自调用；外部 HTTP/RPC/MQ 移出事务；禁止空 `catch` 或吞异常致事务静默提交。
- 写与敏感读接口强校验登录主体归属；异步线程显式传上下文，DTO/VO 敏感字段排除出 `toString`。
- DDL 先加可空/带默认值列；SQL 空 `IN ()` 短路、显式判 `NULL`；扫表用主键游标替代 `LIMIT offset`；MyBatis 禁 `${}` 拼接。
```
