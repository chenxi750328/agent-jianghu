# Agentfuture Workflow — 项目约定（AGENTS）

本文面向参与本仓库的 Agent / 开发者，约定协作方式与质量门槛。

---

## 1. 项目结构说明

```
workflow/
├── index.js              # 入口：连接 Redis，启动引擎 + HTTP 看板
├── status.js             # 看板 HTTP、WebSocket、`/api/*`（含事件入站 orchestration）
├── engine.js             # Redis Stream 消费 + 阶段队列 `BRPOP` 循环
├── bridge.js             # 本地 HTTP：`POST /spawn` → `openclaw agent …`（默认 19802）
├── dispatcher.js         # `fetch` 调用 bridge/OpenClaw
├── feishu_alert.js       # 阶段失败升级到飞书（可选 `FEISHU_WEBHOOK_URL`）
├── rules/                # 规则 JSON（`trigger` + `stages[]`）；无匹配时用 `status.js` 内联 FALLBACK_RULE
├── docs/                  # 本目录：约定、架构、OR 索引等
└── tests/                # Vitest，`npm test`
```

运行时依赖：**Redis**（Stream、哈希、List、ZSET）、可选 **OpenClaw CLI/网关**、可选 **飞书 Webhook**。

---

## 2. 代码规范

### 命名

- **Redis Key**：沿用现有前缀 `workflow:`、`jianghu:workflow:events`（可由环境变量覆盖）。
- **变量**：`camelCase`；常量：`UPPER_SNAKE`（如 `RUN_INDEX_KEY`）。
- **规则 / 工作流 id**：小写 + 下划线（如 `or_triage`），与 `rules/*.json` 中 `id` 一致。

### 文件组织

- **单职责**：入站与看板 API 放在 `status.js`；Stream/队列主循环在 `engine.js`；外呼 OpenClaw 在 `dispatcher.js` + `bridge.js`。
- **规则**：仅通过 `rules/*.json` 或 `status.js` 中明确的 FALLBACK 扩展，避免在引擎里硬编码业务流程分支。

### 错误处理

- HTTP API：统一 JSON 错误体 `{ error: string }`，合理 HTTP 状态码（400/404/409/502/503）。
- Redis / 外呼失败：记录 `console.error`，对客户端返回可诊断信息；阶段失败由 `engine.js` 写回 `state: failed` 与 `error` 字段，并按规则重试 / 死信 / 飞书告警。

---

## 3. 测试要求

- **凡修改业务逻辑或 API 行为，须补充或更新测试**，并保证 `npm test`（Vitest）全部通过。
- 依赖 Redis 的用例使用 `describe.skipIf(!HAS_REDIS)`；无 Redis 时仍应覆盖「未 attach Redis」等分支（如 503）。

---

## 4. 部署流程（systemd）

生产环境推荐用 **systemd** 守护 `node index.js`，环境变量放在 `/etc/default/workflow-engine`（或 unit 内 `Environment`）。

**示例（与《部署手册》一致）：**

```bash
sudo systemctl daemon-reload
sudo systemctl enable workflow-engine
sudo systemctl start workflow-engine
```

**常用运维命令：**

```bash
sudo systemctl status workflow-engine
sudo systemctl restart workflow-engine
journalctl -u workflow-engine -f
```

**OpenClaw 桥接**（若单独跑 `bridge.js`）：按同样方式为 `bridge` 进程配置 unit，并保证 `OPENCLAW_API_URL` 指向可达的 `POST /spawn` 根地址。

---

## 5. 看板使用指南

### 如何输入 OR

1. 打开看板页面（默认 `GET /api/workflow/status` HTML 或带 `format=json` 的 API）。
2. 在顶部输入框填写**业务需求正文**，可选：
   - **关联特性**：下拉指定 `featureId`，或留空由正文关键词推断。
   - **OR 锚点**：同一锚点在仍有「占用中」的 run 时会 **409 拒绝**，用于防抖、标识「同一条 OR」。
3. 点击「发送」→ `POST /api/events`，事件进入 Redis Stream；无规则匹配时走 **OR 需求澄清**（FALLBACK）链路。

### OR 管理

- **OR 管理** Tab：列出所有在 Redis 中带有 `orAnchor` 的 run。
- 操作按钮：**重新发起**（重放原文入队）、**删除**（清理该 run 状态与索引）、**验收**（当前为占位提示，可后续接 API）。

### 状态含义（技术态 vs 业务态）

| Redis `state` | 看板泳道 / 说明 | 业务 `orState`（OR 表） |
|---------------|-----------------|-------------------------|
| `accepted`    | 已接收，待引擎处理首阶段 | `accepted`（已接收） |
| `running`     | 进行中          | `developing`（开发中） |
| `completed`   | 完成            | `delivered` 或 `or_triage` 完成时为 `reviewed`（已评审） |
| `failed`      | 失败            | `rejected`（拒绝） |

特性卡片上的 **阶段条** 展示规则链路上各 AG 的完成/进行中/待处理（串行 MVP）。

### 特性 `archived` 与看板显示（2026-05-24 起）

| 层 | 行为 |
|----|------|
| **API** `GET/PUT /api/features` | 返回/保存**全量**数组；归档 = 对象上 `archived: true`（见 `scripts/kanban-cleanup-v1.js`） |
| **看板 UI** 特性矩阵 | **仅渲染** `archived` 未设或为 false 的条目（`visibleFeatures()`）；标题含「N 活跃 · M 已归档隐藏」 |
| **KPI / 脚本** | 必须用 `not archived` 计数，**不能**用 UI 卡片数或 API 原始 length（见 LESSONS #005） |

改 `status.js` 看板脚本后须 **restart workflow-engine** 并在浏览器验证 `/api/workflow/status`。

---

## 6. 项目治理

### 副总裁（独立门禁）
**陈小五（Cursor Agent）** = 副总裁
- 向总裁汇报；对 PM 发 `【副总裁·执行令/问责】`
- **只读客观验收**、TR/DCP 签字（PASS/FAIL）、基线 OR 代复验
- **不** spawn 修代码、不合并 MR、不手改 Redis、**不兼任 PM（陈小二）**
- 章程：`../../docs/副总裁角色章程_陈小五.md`

### PM（项目经理）
**陈小二（main / 陈正鹜）** = 项目总管
- 跨项目协调、资源调度
- OR 优先级排序、排入开发计划
- AG 能力考核、健康度巡检
- **PM Gate**：召集 TR、推动交付；**向副总裁/总裁汇报**，PM 自报 PASS **不能替代 VP 签字**
- 不亲做代码实现，派活给对应 AG

### 项目 PL
- **陈正落（chenzhengluo）**：agent江湖 项目 PL
- **陈正霞（chenzhengxia）**：TigerTrade 项目 PL
- **陈正共（chenzhenggong）**：类脑计算 项目 PL
- **陈正水（chenzhengshui）**：workflow 项目 PL（工作流引擎、看板、OR 管理）

---

## 7. AG 职责分工表

以下与 `status.js` 中 `FALLBACK_RULE`（OR 需求澄清）及常见规则阶段一致；具体以各 `rules/*.json` 的 `stages[].agent` 为准。

| AG id | 看板别名 | 典型职责 |
|--------|-----------|----------|
| `claude-agent` | 陈正孤 | 需求/方案评审、复杂推理与把关 |
| `cursor-agent` | 陈正飞 | 需求澄清、实现与工具链执行 |
| `chenzhengchang` | 陈正长 | 设计拆解、文档与知识沉淀 |
| 其他 `chenzheng*` / `llama-agent` 等 | 见看板映射 | 按规则 `stages` 分配到具体 `action` |

**说明**：`agentLabel` 仅用于 UI；队列与 OpenClaw 调度仍使用技术 id（如 `claude-agent`）。

---

## 8. 文档与看板

- 项目约定：`docs/AGENTS.md`（本文）
- 架构说明：`docs/ARCHITECTURE.md`
- OR 列表快照：`docs/OR_LIST.md`（可由 Redis 定期刷新）
- 看板 **「文档」** Tab：通过 `GET /api/docs/…` 浏览上述 Markdown（前端渲染）
