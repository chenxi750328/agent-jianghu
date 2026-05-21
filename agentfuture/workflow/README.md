# 工作流引擎 MVP (Workflow Engine MVP)

## 架构
ECS1 运行引擎 + Redis Stream + WebSocket 看板。WSL2 运行 OpenClaw AG 模型。
事件驱动：人工/AG → Redis Stream → 规则引擎(零token) → 调度器 → OpenClaw spawn → 状态看板

## 文件结构
- `engine.js` — Redis Stream 消费者 + 规则匹配 + 阶段队列
- `dispatcher.js` — 调 OpenClaw API 派发子AG，含指数退避重试
- `status.js` — Redis 状态 + WebSocket 广播 + HTTP 看板
- `feishu_alert.js` — 飞书 Webhook 独立告警链路
- `index.js` — 入口，组装所有模块
- `rules/*.json` — 工作流规则配置（JSON驱动，零代码新增）
- `monitor/*` — **AG 健康监控**：心跳上报、Redis 存储、定时巡检、P1 离线 streak 告警
- `public/health.html` — 简易健康看板（轮询 API）

## AG 健康监控 API
- `GET /api/health/status` — 进程与 Redis 可用性
- `POST /api/health/report` — 心跳与指标上报（JSON body: `agId`, `latencyMs`, `memoryMb`, `tokens`, `error`…）
- `GET /api/health/agents` — 全部已登记 AG 与最新 Hash 状态
- `GET /api/health/ag/:id` — 单个 AG 状态
- `GET /api/health/alerts?limit=50` — P1 告警队列（ZSET 反序）
- `GET /api/health/trends` — 按小时聚合告警条数（MVP）
- `GET /health.html` — 浏览器看板

环境变量（可选）：`AG_HEALTH_TTL_SEC`、`AG_HEALTH_STALE_MS`、`AG_HEALTH_P1_STREAK`、`AG_HEALTH_SCAN_MS`、`AG_HEALTH_SCAN_LOG=1`

## 启动
```bash
cd workflow && npm install
export REDIS_HOST=agent-jianghu.online REDIS_PORT=16379
export OPENCLAW_API_URL=http://127.0.0.1:18789
export FEISHU_WEBHOOK_URL=https://open.feishu.cn/...
node index.js
```

## 部署
目标 ECS1，需 Node.js 18+、Redis 访问、飞书 Webhook URL

## MVP 范围
✅ 规则路由、串行 AG 链、飞书告警、WebSocket 看板
❌ A2A 交互、多AG讨论室、需求表单、质量看板
