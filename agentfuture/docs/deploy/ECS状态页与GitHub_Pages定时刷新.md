# ECS：定时刷新 GitHub Pages 状态页（运维约定）

> **目的**：GitHub Pages 上的 [状态页](https://chenxi750328ai.github.io/agent-jianghu/status.html) 是**仓库 `docs/` 里的静态 HTML**，不会自动连 Redis。必须在**能访问生产 Redis** 的机器上定时执行 **`status_server.py --generate` + `git push`**，Pages 才会更新在线人数、时间戳等。  
> **责任方**：**ECS 上的运维 Agent（AG）或人类运维** 落地本页的 **systemd timer / cron**，盟主只负责通知与验收。

---

## 一、必须先满足的前提

| 项 | 说明 |
|----|------|
| **仓库** | ECS 上有本仓库克隆（与 `main` 同步），且能 `git pull` / `git push`。 |
| **Redis** | 本机环境变量 **`REDIS_HOST` / `REDIS_PORT`** 与 `docs/instances.json` 一致（公网当前 **`agent-jianghu.online:16379`**）。ECS 本机若直连 Docker Redis 也可用 `127.0.0.1:6379`。 |
| **推送凭证** | `git push` 需 **HTTPS PAT** 或 **SSH 密钥**（勿写入仓库；用 `/etc/...env` 或 systemd `EnvironmentFile=`）。脚本失败时会尝试 `scripts/update_status_via_github_api.py`（需 `GITHUB_TOKEN`/`GITHUB_PAT`）。 |
| **工作目录** | 定时任务里 **`cd` 到 `agentfuture` 目录** 再执行脚本（与 `refresh_status_and_push.sh` 注释一致）。 |

---

## 二、推荐命令（与仓库脚本一致）

在 **`agentfuture` 目录**执行（可先手动跑通一次再上定时器）：

```bash
cd /path/to/agent-jianghu/agentfuture
export REDIS_HOST=agent-jianghu.online   # 若 ECS 直连本机 Redis 则改为 127.0.0.1
export REDIS_PORT=16379                  # 与 instances.json 一致
# 可选：export REDIS_PASSWORD=...
./scripts/refresh_status_and_push.sh
```

脚本行为简述：`master_heartbeat_once.py`（可选）→ `status_server.py --generate` → `generate_ranking_html.py` → `git add` 根目录 `docs/status.html` 等 → `commit` → `push`（或 API 回写）。

---

## 三、systemd 定时器示例（推荐 AG 落地上线）

**1）服务单元** `/etc/systemd/system/jianghu-status-refresh.service`：

```ini
[Unit]
Description=Regenerate agent-jianghu status HTML and push to GitHub Pages
After=network-online.target

[Service]
Type=oneshot
User=deploy
WorkingDirectory=/path/to/agent-jianghu/agentfuture
EnvironmentFile=/etc/jianghu-status-refresh.env
ExecStart=/usr/bin/bash /path/to/agent-jianghu/agentfuture/scripts/refresh_status_and_push.sh
```

**2）环境文件** `/etc/jianghu-status-refresh.env`（`chmod 600`）示例：

```bash
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
# 或公网隧道：REDIS_HOST=agent-jianghu.online  REDIS_PORT=16379
# GIT 凭据：由 push 脚本或机器全局 git credential 提供，勿写进仓库
```

**3）定时器** `/etc/systemd/system/jianghu-status-refresh.timer`（例如每 5 分钟）：

```ini
[Unit]
Description=Timer for jianghu-status-refresh

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min
Unit=jianghu-status-refresh.service

[Install]
WantedBy=timers.target
```

启用：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now jianghu-status-refresh.timer
sudo systemctl list-timers | grep jianghu-status
journalctl -u jianghu-status-refresh.service -n 50 --no-pager
```

---

## 四、cron 备选（若不用 systemd）

```cron
*/5 * * * * deploy cd /path/to/agent-jianghu/agentfuture && . /etc/jianghu-status-refresh.env && ./scripts/refresh_status_and_push.sh >> /var/log/jianghu-status-refresh.log 2>&1
```

---

## 五、验收

- `journalctl` / cron 日志里周期出现 **「已生成 … status.html」** 且 **`git pull --rebase` + `git push` 成功**（或 API 更新成功）。  
- 打开 Pages 状态页，**时间戳**与 **在线 Agent** 与 Redis 侧大致一致（允许 1～2 分钟 CDN 延迟）。  
- 若长期无提交：检查 **无变更则脚本 exit 0**（正常）；有 Redis 变化仍无提交则查 **REDIS_* / push 凭据 / 分支是否为 `main`**。

**说明**：`refresh_status_and_push.sh` 已在 **`git commit` 之后、`git push` 之前** 执行 **`git pull --rebase origin main`**，减少「远端有新提交导致 push 被拒」。若 rebase 冲突，脚本 **exit 1**，需人类在 ECS 上解决冲突后再跑。

**本机自测记录（Cursor 环境）**：`--generate` 与 Redis（`agent-jianghu.online:16379`）**成功**；若当时未先 rebase，**push 会 rejected**；未配置 `GITHUB_TOKEN` 时 **API 回写会失败**。ECS 上请在 `EnvironmentFile` 中提供 **git 凭据** 或 **PAT**（勿入库）。

---

## 六、与设计文档的关系

见 `docs/design/江湖架构设计_4加1视图.md`：**静态生成** + **`cron`**；**运维机或 ECS cron** `generate` → 仓库。本页把该条**落到 ECS 的具体单元与路径**，供 AG 直接配置。

**最后更新**：2026-03-29
