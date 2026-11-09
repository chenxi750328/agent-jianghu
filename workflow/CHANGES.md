# 代码变更记录 — 2026-05-24

## bridge.js (新增 +58/-4)

**原始 commit**: 149cede (07:45) — 新建 436 行
**后续变更**:
1. `BRIDGE_TASK_MAX_UTF8_BYTES: 12KB → 128KB` — 消除 overflow 截断导致 AG 收不到完整 context
2. 新增 `enqueueSpawn()` — 并发队列，MAX_CONCURRENT_SPAWNS=2，防止 36 个 openclaw 子进程同时启动塞爆 gateway session pool
3. `/health` GET endpoint — watchdog 健康检查改用 GET，不再用 POST /spawn 空 payload（返回 400）
4. `chown cx:cx` — 文件权限修复

## dispatcher.js (新增 +2/-2)

**原始 commit**: 149cede (07:45) — 新建 439 行
**后续变更**:
1. 移除 E2BIG 截断保护逻辑 — engine 端已做截断

## engine.js (git 外维护)

**今天变更**:
1. `scanFeaturesLoop()` — 自动扫描 planning features 并入队
2. 分层 agent 分配 — cursor-agent×2 + claude-agent×1
3. 批量上限 MAX_PER_CYCLE=3
4. Stage complete 后自动回写 feature status 到 workflow:features
5. **2026-05-25**：`scanFeaturesLoop` 默认周期间隔 60s→**120s**（`WORKFLOW_FEATURE_SCAN_INTERVAL_MS`，缓解 stage_queue 相对串行消费积压）；`baseline-data-pipeline` 期望 tick 率同步使用该变量

## status.js (git 外维护)

**今天变更**:
1. `kanbanBadge` 加 `origin: 'FEATURE'/'OR'` 区分
2. 新增 `.kb-badge--is-or` CSS 类（黄色徽标）

## 新增模块

- **deploy/systemd/** — dev/staging/prod 三环境分离 service 文件
- **AGENTS.md 铁律 7/8/9** — 禁止裸奔部署、CI 全覆盖、代码修改归属

## feat-52 基线数据采集管道（2026-05-25）

- 新增 `baseline-data-pipeline.js`：`scanFeaturesLoop` 周期 tick → Redis；`pm.data_gap_rate` 对齐的缺口率估算；15 分钟采集延迟 SLO。
- `GET /api/baseline-pipeline/health` — 监控/编排拉取。
- 文档 `docs/baseline-data-pipeline.md` + Vitest `tests/baseline-data-pipeline.test.js`。

## feat-57 利用率与饱和度仪表（2026-05-25）

- 新增 `utilization-saturation-dashboard.js`：Redis 样本环、`scanFeaturesLoop` 时间片饱和度代理、`GET /api/utilization-dashboard/summary`、`GET /api/utilization-dashboard/export.csv`、`POST /api/utilization-dashboard/ingest`。
- `productivity-metrics-dictionary.js`：`pm.gpu_util_ratio` / `pm.cpu_util_ratio` / `pm.timeslice_saturation`，`DICTIONARY_VERSION` → `1.0.1`。
- 文档 `docs/utilization-saturation-dashboard.md` + Vitest `tests/utilization-saturation-dashboard.test.js`。

## baseline-deviation-alert.js + scripts/simulate-baseline-deviation-alert.js（feat-53）

- SR **基线与实际偏差告警**（目录 id `feat-53`，父 `feat-51`）：按词典 `pm.deviation_ratio` 计算相对基线偏差率，超阈值时 **飞书 webhook（可选）+ JSONL 落盘（看板/运维侧可追溯）**。
- 验收演练：`node scripts/simulate-baseline-deviation-alert.js`（可用 `SIM_ACTUAL` / `SIM_BASELINE` / `SIM_THRESHOLD_ABS` / `BASELINE_DEVIATION_ALERT_LOG` 覆盖）。

## channel-adapter.js（feat-88）

- SR **多渠道触发适配器骨架**（父 `feat-90`）：`POST /api/webhooks/channel/{feishu,slack,timer}` 解析样例 JSON → Redis `workflow:channel_ingest_log`；`GET /api/channel-adapters/ingests`；支持 Slack/飞书 `url_verification` challenge。
- 文档 `docs/channel-adapter.md` + Vitest `tests/channel-adapter.test.js`。

## feat-90 定时触发与窗口合并（2026-05-25）

- 新增 `timer-merge-window.js`：同源键（`mergeKey` > `correlationKey` > `timerId`）在 **默认 5 分钟**（`mergeWindowMs` 可覆盖，10s–10min）内共享 **`mergeRunId`**（Redis Lua + `workflow:timer_merge_h:*` HASH）。
- `status.js`：`POST .../channel/timer` 响应增加 `merge`；ingest 行写入 `mergeRunId` / `mergedInWindow` / `mergeFreshWindow`。
- Vitest `tests/timer-merge-window.test.js`；`docs/channel-adapter.md` 更新。

## feat-91 多来源输入去重与溯源（2026-05-25）

- `channel-adapter.js`：`buildChannelSourceDedupKey`；ingest 行可选 `sourceDedupKey`。
- `status.js`：`POST /api/webhooks/channel/*` 响应 `sourceDedupKey` + 提示；`POST /api/events` 支持 `sourceDedupKey`/`channelDedupKey`（无 `orAnchor` 时合成 `SRC-*` 锚点，活跃期内 409 去重）；Stream payload 附带溯源字段。
- Vitest：`tests/channel-adapter.test.js`、`tests/status.test.js`；`docs/channel-adapter.md`。

## control-experiment-dispatcher.js（feat-56）

- SR **对照实验任务派发器**（目录 id `feat-56`，父 `feat-57`）：单次派发生成 **共享 `taskIdPrefix`** 的两条 `taskInstanceId`；`POST /api/experiment-control/dispatch`、`GET /api/experiment-control/last`；文档 `docs/control-experiment-dispatcher.md`；脚本 `scripts/simulate-experiment-dispatch.js`；Vitest `tests/control-experiment-dispatcher.test.js`。
