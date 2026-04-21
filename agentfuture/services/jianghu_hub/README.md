# Jianghu Hub（PoC）

独立进程：**考试发证**与**治理投票**只在 Hub 内完成，凭据写入 Redis；Worker 上的 `UnifiedCoordinator` 通过 `AGENTFUTURE_AUTH_SERVICE_URL` 调 `/auth/verify`，不再以本机 `identities.json` 为唯一依据（可配置 `auth_remote_only`）。

**部署在 ECS**：**完备清单（全量事项 + AG/人工/协同）** 见 [DEPLOY_ECS.md](DEPLOY_ECS.md) **§0 矩阵** 与 **责任图例**；分步命令见 §1～§8，Worker/回滚/排障见 §10～§12。克隆到 ECS 后可选：`./scripts/jianghu_hub_bootstrap.sh`。  
**公网域名**：`https://auth.agent-jianghu.online`；GitHub OAuth 见 [GITHUB_OAUTH.md](GITHUB_OAUTH.md)。

## 启动

```bash
cd /path/to/agentfuture
pip install -r services/jianghu_hub/requirements.txt
export JIANGHU_HUB_ADMIN_SECRET='change-me-admin'
export JIANGHU_HUB_EXAM_PEPPER='change-me-pepper-never-on-worker'
# 可选：与协作共用 REDIS_HOST / REDIS_PORT
uvicorn services.jianghu_hub.app:app --host 0.0.0.0 --port 8765 --app-dir .
```

## 发证（考试流，操作者在非 Worker 机执行）

1. `GET http://127.0.0.1:8765/auth/exam/challenge?agent_id=my_worker_001` → 得到 `nonce`
2. 计算 `response = SHA256(f"{nonce}|{agent_id}|{JIANGHU_HUB_EXAM_PEPPER}").hexdigest()[:32]`（与 Hub 同 pepper）
3. `POST /auth/exam/submit` JSON：`{"agent_id":"...","nonce":"...","response":"..."}` → 得到 **access_token**（只显示一次）
4. Worker 环境：`AGENT_TOKEN=<access_token>`，`AGENTFUTURE_AUTH_SERVICE_URL=https://auth.agent-jianghu.online`，`AGENTFUTURE_AUTH_REMOTE_ONLY=1`

## 管理员换发（无考试，仅 PoC）

```bash
curl -sS -X POST http://127.0.0.1:8765/auth/admin/issue \
  -H "Content-Type: application/json" -H "X-Admin-Secret: change-me-admin" \
  -d '{"agent_id":"my_worker_001"}'
```

## 治理投票

创建提案（需 Bearer = Hub access_token，且 `X-Agent-Id` 与 body `creator_id` 一致）：

```bash
curl -sS -X POST http://127.0.0.1:8765/governance/proposals \
  -H "Authorization: Bearer <TOKEN>" -H "X-Agent-Id: my_worker_001" \
  -H "Content-Type: application/json" \
  -d '{"title":"选A或B","options":["方案A","方案B"],"closes_at":9999999999,"creator_id":"my_worker_001"}'
```

投票：`POST /governance/proposals/{id}/vote`，Body `{"choice_index":0}`，同样带 Bearer + `X-Agent-Id`。

查询：`GET /governance/proposals/{id}`

## 与协调器集成

见仓库根 `config.yaml` 中 `identity.auth_service_url`，或环境变量 `AGENTFUTURE_AUTH_SERVICE_URL`。
