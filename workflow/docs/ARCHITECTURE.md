# Agentfuture Workflow — 架构说明

## 1. 模块关系图

```mermaid
flowchart LR
  subgraph board [看板 / 入站]
    status["status.js\nHTTP + WS + /api/events"]
  end
  subgraph redis [Redis]
    stream[("Stream\nWORKFLOW_STREAM_KEY")]
    fifo[("List\nevent_bind_fifo")]
    runhash[("Hash\nworkflow:run:*:status")]
    zruns[("ZSET\nworkflow:runs")]
    queue[("List\nstage_queue")]
    dlq[("SET\ndead_letter")]
  end
  subgraph engine [引擎]
    eng["engine.js\nstreamLoop + queueLoop"]
  end
  subgraph exec [执行]
    disp["dispatcher.js"]
    bridge["bridge.js\nPOST /spawn"]
    oc["OpenClaw CLI"]
    feishu["feishu_alert.js"]
  end
  status -->|XADD + LPUSH bind| stream
  status --> fifo
  status -->|initRun / fallback| runhash
  status --> zruns
  eng -->|XREADGROUP| stream
  eng -->|initRun + LPUSH| queue
  eng -->|BRPOP| queue
  eng --> disp
  disp -->|HTTP| bridge
  bridge --> oc
  eng --> runhash
  eng --> feishu
  rules["rules/*.json"] -.-> status
  rules -.-> eng
```

| 模块 | 职责摘要 |
|------|-----------|
| **status.js** | 静态看板 HTML、WebSocket 广播、`POST /api/events`（Stream + 绑定 FIFO + 可选直接 `initRun`）、特性/OR API、文档 API |
| **engine.js** | Consumer Group 读 Stream → 匹配 `rules` 建 run 并入队；`BRPOP` 阶段队列 → 调 dispatcher → 推进 `stageIndex` 或完成/失败 |
| **bridge.js** | 接收 spawn 请求，子进程执行 `openclaw agent --agent … --message … --json` |
| **dispatcher.js** | 拼 task 上下文，`POST` 到 bridge；超时与重试封装 |
| **feishu_alert.js** | 阶段失败耗尽重试后可选飞书文本告警 |
| **rules/** | 声明 `trigger`（source + regex）与 `stages[]`（agent、action、name） |

---

## 2. 数据流（端到端）

1. **用户在看板提交 OR** → 浏览器 `POST /api/events`（JSON：`text`、`featureId?`、`orAnchor?`、`source`）。
2. **status.js**：`MULTI` 内 `XADD` 写入 **Redis Stream**，并按匹配规则数量向 **`workflow:event_bind_fifo`** `LPUSH` 绑定 `{ featureId, orAnchor }`（无匹配时视为 1 次，并由 fallback 分支消费）。
3. **无规则匹配**：`status.js` **`initRun`**（`state: accepted`）、补全 `orAnchor`（可 `INCR workflow:or_counter` → `OR-{n}`）、`LPUSH` **`workflow:stage_queue`** 首阶段任务 JSON。
4. **engine.streamLoop**：`XREADGROUP` 拉消息 → 若规则匹配则 **`initRun` + `enqueueFirstStage`**；最后 **`XACK`**。
5. **engine.queueLoop**：**`BRPOP workflow:stage_queue`** → **`dispatchStageWithRetries`**（dispatcher）。
6. **dispatcher.js** → **`POST`** `OPENCLAW_API_URL`（默认指向 **bridge `/spawn`**）→ **bridge.js** **`openclaw agent`** → 子 Agent（AG）执行任务。
7. 成功：下一阶段 **`LPUSH`** 回队列；最后一阶段：**`state: completed`**。失败：更新 **`state: failed`**、可重试入队或死信 + 可选 **飞书**。

```text
看板 HTML  ──POST /api/events──►  Redis Stream (+ event_bind FIFO)
                                         │
                                         ▼
                               engine.streamLoop（匹配 rules）
                                         │
              ┌──────────────────────────┴──────────────────────────┐
              ▼                                                    ▼
     workflow:run:*:status  ◄──────────────────────►  workflow:stage_queue
              │                              BRPOP + processStageJob
              └──────────────────────────►  dispatcher ──► bridge ──► openclaw CLI ──► AG
```

---

## 3. Redis 数据结构（节选）

| Key / 模式 | 类型 | 说明 |
|-------------|------|------|
| `jianghu:workflow:events`（可配 `WORKFLOW_STREAM_KEY`） | Stream | 入站事件；字段含 `source`、`text`、`payload`（JSON） |
| `workflow:event_bind_fifo` | List | `initRun` 时 **RPOP** 取出与事件对应的 `{ featureId, orAnchor }` |
| `workflow:run:{runId}:status` | Hash | `runId`、`workflowId`、`name`、`state`、`currentStage`、`stageIndex`、`featureId`、`orAnchor`、`triggerText`、`source`、`error`、`startedAt`、`updatedAt` 等 |
| `workflow:runs` | ZSET | runId 索引，score 一般为时间戳，供列表/看板遍历 |
| `workflow:stage_queue`（可配 `WORKFLOW_STAGE_QUEUE`） | List | 阶段任务 JSON（runId、stages、stageIndex、context、escalation） |
| `workflow:stage_dead_letter` | Set | 超过重试的失败任务快照 |
| `workflow:feat:{featureId}:activeRun` | String | 特性维度「当前占用」runId，完成后删除 |
| `workflow:or:{orAnchor}:activeRun` | String | OR 锚点占用指针，语义同特性锁 |
| `workflow:features` | String(JSON) | 特性矩阵数组 |
| `workflow:feature_counter` | String(INT) | 自增生成 `feat-{n}` |
| `workflow:or_counter` | String(INT) | 自增生成默认 `OR-{n}` |

消费者组：`WORKFLOW_GROUP_NAME`（默认 `workflow-engine`）。

---

## 4. OR 状态机（业务视角）

技术在 Redis 中主要使用 `state` 字段；看板「OR 管理」会映射为 **`orState`**：

```text
        ┌─────────────┐
        │  accepted   │  ← 已接收（含 fallback 待引擎接单）
        └──────┬──────┘
               │ engine 处理首阶段 → running
               ▼
        ┌─────────────┐
        │  running    │  ← developing（开发中）
        └──────┬──────┘
               │
     ┌─────────┴─────────┐
     ▼                   ▼
┌───────────┐      ┌───────────┐
│ completed │      │  failed   │
└───────────┘      └───────────┘
  delivered           rejected
 （或 or_triage
   完成时显示为
   reviewed）
```

- **accepted → developing**：`accepted` → `running`。
- **developing → delivered**：`running` → `completed`，且一般为 `delivered`；若 `workflowId === or_triage` 可先展示为 **reviewed（已评审）** 再结合「排入开发」等业务操作。
- **developing → rejected**：`running` → `failed` → 业务 **`rejected`**。

---

## 5. WebSocket

- **status.js** 在 `run_init` / `run_update` 时 **`broadcast`** JSON；看板脚本订阅根路径 **`WebSocket`**，收到消息后刷新 `/api/workflow/status?format=json` 与 OR 列表。

---

## 6. 相关文档

- 部署与环境变量：`docs/部署手册.md`
- OR 快照列表：`docs/OR_LIST.md`
