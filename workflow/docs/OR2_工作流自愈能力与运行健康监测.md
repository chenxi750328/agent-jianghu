# OR2 工作流自愈能力与运行健康监测

> 当前工作流引擎 MVP 在做功能验证时发现，核心链路（事件驱动 → 规则匹配 → 调度 → bridge → OpenClaw AG 执行 → 状态回写）存在多个无自愈能力的死点。一旦某个环节卡住，**没有自动化机制检测、重试或告警**，必须人工巡检 Redis 数据才能发现。本 OR 目标是补齐这些埋点，使引擎能在定义好的边界内自我恢复，仅在升级/求助场景才需要 PL 介入。

- **提出人**: 陈小二（发现并诊断）
- **提出日期**: 2026-05-22
- **优先级**: P1（系统稳定性）
- **关联工作流**: `or_triage`（FALLBACK_RULE）、`ag_health_monitor`（已存在规则）

---

## 1. 背景与现状

### 发现的故障

2026-05-22 运维巡检发现：

| 问题 | 影响 |
|------|------|
| **bridge 卡死**：`bridge.js`（19802）进程活，但 `POST /spawn` 响应超时>120s，engine 的 `dispatchStage` 持续等待但无超时补 | 引擎后续所有 stage 排队积压，无法推进 |
| **8 个 run 卡在 accepted**：全部被 `or_triage` 规则接受，但 bridge 不通 → 无任何 stage 被真正调度 | 工作流完全停摆，无日志告警 |
| **AG健康监控 run 卡在 running（24h+）**：`currentStage: 方案评审`，`updatedAt` 停在 2026-05-21 16:02，引擎认为它还在运行 | 该 run 的 slot 永久占用，无法重试或释放 |
| **死信队列无人消费**：`deadLetterKey`（`workflow:stage_dead_letter`）有内容但引擎没有巡检 | 告警链路 `feishu_alert.js` 虽有实现但从未被调用（bridge 先超时，`retry` 永远碰不到 `deadLetter`） |
| **无队列积压告警**：`workflow:stage_queue` 累积了 8 条 pending 但没有阈值检查或通知 | PL 无从知晓系统在空转 |

### 根因

全部是 MVP 只测了 happy path 的后果。异常路径完全没有覆盖。

---

## 2. 需求说明

### 2.1 功能性需求

| # | 需求 | 验收标准 |
|---|------|---------|
| R1 | **bridge 连通性自检**：engine 或独立巡检线程每 30s 对 bridge 的 `/health` 端点做 liveness probe | 连续 3 次失败 → 状态标记为 `bridge_down`，飞书告警；恢复后自动解除 |
| R2 | **stage 超时 watchdog**：引擎为每个 `running` 的 stage 注册超时计时器（`timeout_seconds`），到期未收到完成信号 → 标记失败并触发重试逻辑 | 超时后 `maxRetries` 耗尽 → 进死信 + 飞书告警；重试成功则解除 |
| R3 | **队列积压告警**：stage_queue 长度超过阈值（默认 10）或停留 >5 分钟未消化 → 飞书告警包含队列长度和最早条目时序 | 阈值和检查间隔可配置 |
| R4 | **dead-letter 消费通知**：引擎或巡检线程每 60s 检查死信 key 是否有内容，非空则飞书推送摘要 | 每通知一条即从死信删除（避免重复） |
| R5 | **状态一致性巡检**：每 60s 扫描 `workflow:run:*:status`，标记 state=running 但 `updatedAt > timeout_seconds*2 + now` 的 run 为 `zombie`，触发告警 | 标记 `zombie` 后不再占用 slot；可人工恢复 |
| R6 | **飞书告警通道**：使用已有的 `feishu_alert.js`，告警信息包含：工作流 ID、runId、stage、错误原因、时间戳 | 已验证可用 |

### 2.2 非功能性需求

- **巡检自身健壮**：告警逻辑如果抛出异常，只打 log 不导致 engine 崩溃
- **配置驱动**：所有阈值和开关（enable/disable 各巡检项）在环境变量或规则 json 中
- **幂等**：重复巡检不产生多余告警

---

## 3. 实现建议

### 3.1 受影响模块

| 模块 | 改动范围 | 预计行数 |
|------|---------|---------|
| `engine.js` | 新增：stage watchdog timer、queue backlog check、dead-letter consumer、bridge liveness | ~80 行 |
| `bridge.js` | 新增：`GET /health` 端点返回 `{ ok: true, uptime }` | ~10 行 |
| `feishu_alert.js` | 无需改动 | 0 行 |
| `rules/*.json` | 可选：在 escalation 段新增 `watchdog.enabled` 开关 | ~1 行 |

### 3.2 不纳入（P2+）

- **自动恢复 bridge**：检测到 bridge 死掉后自动重启进程（需要 systemd or PM2 支持，另起 OR）
- **run 自动暂停/恢复**：先留人工接口，自动化后续视效果补

---

## 4. 工作流规则建议

建议新增一个 `system_health` 工作流规则（与现有 `ag_health_monitor` 互补——后者是带 AG 参与的设计/开发，前者是引擎内联的自维护）：

| 字段 | 值 |
|------|-----|
| id | `system_health` |
| name | 引擎自维护健康检查 |
| 触发方式 | 引擎启动 + 60s 定时 |
| 阶段 | 无（全部引擎内联） |
| 告警 | 飞书 |

---

## 5. 关联

- **LESSONS.md**：本 OR 修复后的运营经验应追加至 LESSONS 文档（bridge 卡死场景 + stage 超时场景）
- **ARCHITECTURE.md**：新增自愈模块需要更新 4+1 视图中的进程视图和 DFX 描述
- **端到端测试报告.md**：补充异常恢复场景的 TC（bridge 断线、stage 超时、dead-letter 告警）
