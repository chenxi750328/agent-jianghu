# 架构设计 Checklist

**负责人**：陈正孤  
**版本**：v1.0 | **日期**：2026-05-22  
**状态**：已通过团队评审（2026-05-22）

---

领域级检查项：**数据流、4+1 与接口契约**。方案评审须在 MR/设计说明中逐项自勾并由评审方确认。**AG 别名**：`claude-agent`（协同以 `docs/AGENTS.md` 为准）。

## 4+1 视图与设计完整性

- [ ] **必选** **4+1 视图齐备**：逻辑、进程、开发、物理、场景（用例）五视角在设计说明或可引用附件中均已覆盖；与 `docs/ARCHITECTURE.md` **一致或可解释差异**
- [ ] **必选** **数据流图完整性**：自 HTTP 事件入站至「最终状态」端到端每条分支（成功/重试/死信）在图上可追踪
- [ ] 逻辑视图与 `docs/ARCHITECTURE.md` 模块图、mermaid **一致或可解释差异**

## 端到端逻辑与跨阶段传递

- [ ] **必选** **跨阶段数据传递**：`context` / `stageOutputs`（或继任方案）在各 stage 的输入输出表已写明（防 `docs/LESSONS.md` #001 复发）

## 接口契约（HTTP / WS）

- [ ] **必选** **接口契约**：本次变更涉及的公开 HTTP API 已按「方法+路径 / 请求体 Schema / 响应与 `{ error }` / 示例」对齐 MR 或 `docs/` 条目；推荐 OpenAPI 3.x **不得在无契约更新的情况下静默改语义**
- [ ] **`/api/events`、`/api/ors`、`/api/docs`、`/api/features`、`/api/workflow/status`** 等与 WebSocket 推送若涉及语义变更，**Schema 与本附件下文或 MR 联结工件一致**，并已安排前后端联调

### 本项目常见数据流明细（示意，随实现演进）

以下为当前主路径文字说明，可供画图与对齐实现；具体键名/前缀以实现与 `ARCHITECTURE.md` 为准，须与运行时配置一致：

- **`POST /api/events`** → Redis Stream（默认 `jianghu:workflow:events`，可配置）→ `workflow:event_bind_fifo` 绑定 `{ featureId, orAnchor }` → `engine.streamLoop` 规则匹配 → `initRun` + `workflow:stage_queue` → `engine.queueLoop` → `dispatcher` → `bridge` `/spawn` → OpenClaw Agent；阶段输出经 `context`（含 `stageOutputs`）向下游传递。
- Redis Key 前缀、TTL / 过期与清理策略与方案描述一致且有运维可见性。
- OpenClaw / Bridge **超时**、重试、幂等或去重语义在设计中已写明。

## Redis 与进程侧连接拓扑

- **拓扑完整性**：引擎侧同时使用 Stream 阻塞读与队列 `BRPOP` 等阻塞语义时，须避免单连接互相阻塞；实现上常以根连接 **`duplicate()` 拆为至少两条独立客户端**（如 `streamRedis` / `queueRedis`），不得以不加限定的「全流程共享单连接」表述带过。
- 消费者组、`workflow:` / `jianghu:workflow:*` 等前缀与 `AGENTS.md`、部署配置一致或可解释差异。
- WebSocket / 轮询刷新对视图的最终一致性有影响时，写明延迟预期。
- **物理拓扑**：安全组 / Redis ACL / 网络收口与方案一致（生产须明示）。

---

## WebSocket — 服务端推送事件 Schema（看板）

**语义**：与 HTTP 同源，由 `index.js` 将 `ws` 的 `WebSocketServer` 挂在现有 HTTP `server`；前端典型地址 `ws:` / `wss:` + `location.host + '/'`。设计/MR **须**写明事件载荷字段；变更视为契约并联调前端。

**消息 envelope（JSON）**

```yaml
type: object
required: [ type ]
properties:
  type:
    type: string
    enum:
      - hello
      - run_init
      - run_update
    description: 事件类型；枚举扩展须在 MR 中更新本节与前端处理分支
discriminator:
  propertyName: type
oneOf:
  - type: object
    required: [ type, ts ]
    properties:
      type: { const: hello }
      ts: { type: integer, description: 服务端时间戳（毫秒）；连通性自检 }
  - type: object
    required: [ type, runId, meta ]
    properties:
      type: { const: run_init }
      runId: { type: string, description: 运行 UUID }
      meta:
        type: object
        description: 初始化元数据；至少含 featureId、orAnchor；可含 workflowId、workflowName、stages、escalation 等
        properties:
          featureId: { type: string }
          orAnchor: { type: string }
  - type: object
    required: [ type, runId, status ]
    properties:
      type: { const: run_update }
      runId: { type: string }
      status:
        type: object
        description: 与 `GET /api/workflow/status`、`listOrRuns` 对齐的快照片段；字段以代码为准
```

---

## HTTP `/api/events` — 契约摘要（与 OpenAPI/MR 一致）

以下为常见字段摘要；**精确 Schema 以 MR 中联结的 OpenAPI 或代码校验为准**。

```yaml
type: object
required: []
properties:
  text:
    type: string
    description: OR 正文；服务端 trim；最大长度等业务规则以实现为准
  message:
    type: string
    description: text 的同义字段（二选一即可）
  featureId:
    type: string
  feature:
    type: string
    description: featureId 同义字段
  orAnchor:
    type: string
  or:
    type: string
    description: orAnchor 同义字段
  source:
    type: string
    description: 来源标识；默认 human_chat 等
```

成功体须含 `ok`、`id`、`matchedRules`、`stream`、`featureId` 等与设计一致字段；典型错误含 `409`（占用）、`413`、`503`（Redis 未就绪）等，与 `docs/AGENTS.md` 统一 `{ error }` 体一致。

---

**不适用项**：在评审表中标注 **NA + 理由**。
