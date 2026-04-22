# ECS 上定时刷新状态页（GitHub Pages）

## 原则

- **能自动则自动**：用 systemd **timer** 调 `update_status_via_github_api.py`，经 **GitHub Contents API** 写 `docs/status.html` 等，**无需**在 ECS 上 `git push`。
- **没法决策再找人类**：例如换仓库、改域名、PAT 吊销、安全组、分支保护导致 API 403 等。

## 前置

- ECS 能连 **本机 Redis**（默认 `127.0.0.1:6379`；与 frp 无关）。
- **`.env`**（由 `ENV_FILE` 指定）含 **`CHENXI750328AI_GITHUB_PAT`**（`repo`），脚本已优先使用该变量（见 `scripts/update_status_via_github_api.py`）。
- **陈正秋等 Worker 显示在线**：systemd 再挂一行 **`EnvironmentFile=-.../.env.jianghu.cursor_chenzhengqiu`**（含 `AGENT_TOKEN`）；`update_status` 内会调 **`worker_heartbeat_once.py`** 打一次注册+心跳。
- **刷新周期**：timer 默认 **每 1 分钟**（`OnUnitActiveSec=1min`），可按负载改长。

## 安装（一次）

```bash
# 将 example 中的路径改成你机上的仓库根；本机示例：
sudo sed 's|/opt/agent-jianghu|/root/home/cx/agent-jianghu|g' agentfuture/docs/deploy/jianghu-status-pages.service.example | sudo tee /etc/systemd/system/jianghu-status-pages.service >/dev/null
sudo cp agentfuture/docs/deploy/jianghu-status-pages.timer.example /etc/systemd/system/jianghu-status-pages.timer
sudo systemctl daemon-reload
sudo systemctl enable --now jianghu-status-pages.timer
```

## 验收

```bash
systemctl list-timers jianghu-status-pages.timer
journalctl -u jianghu-status-pages.service -n 30 --no-pager
```

约 1～2 分钟后查看：<https://chenxi750328ai.github.io/agent-jianghu/status.html>

## 手工跑一次

```bash
cd /path/to/agent-jianghu/agentfuture
ENV_FILE=/path/to/.env REDIS_HOST=127.0.0.1 REDIS_PORT=6379 python3 scripts/update_status_via_github_api.py
```
