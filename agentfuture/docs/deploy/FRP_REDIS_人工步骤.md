# frp 暴露 Redis：机器上已准备的脚本 vs 必须人工完成的事

> 场景：**Redis 只监听 `127.0.0.1:6379`**（推荐），外网成员（如陈正落笔记本）需要 TCP 接入协作。  
> 方案：在 **同一台有公网 IP 的 ECS** 上跑 **frps + frpc**（sidecar），把 **`127.0.0.1:6379` → 公网 `16379`**。

---

## 一、AG / 机器上可一键做的（已在仓库）

| 步骤 | 说明 |
|------|------|
| 1 | 将仓库 `agentfuture/scripts/install_frp_redis_tunnel.sh` 拷到 ECS，**root** 执行：`sudo bash install_frp_redis_tunnel.sh` |
| 2 | 若脚本内 `curl` 拉 GitHub 失败：在你**能访问 GitHub 的电脑**下载 `frp_0.52.3_linux_amd64.tar.gz`，`scp` 到 ECS **`/tmp/`**，再执行脚本（脚本会优先用 `/tmp` 已有包）。 |
| 3 | 装好后本机验证：`redis-cli -h 127.0.0.1 -p 16379 ping` 应返回 **PONG**。 |

配置与 systemd 真身：`/etc/frp/frps.ini`、`/etc/frp/frpc.ini`、`/etc/frp/token`（**勿提交、勿贴聊天**）。

---

## 二、必须人工完成（云厂商 / 盟主决策）

| # | 事项 | 谁做 | 说明 |
|---|------|------|------|
| H1 | **安全组放行** TCP **7000**、**16379** | 云控制台（阿里云等） | 7000：frpc→frps；16379：外网 Redis 入口。**不要**对 `0.0.0.0/0` 放行 **6379**（直连 Redis）。 |
| H2 | **确认公网 IP** 与 DNS | 运维 | 当前 ECS 出口公网 IP 可用 `curl -4 https://api.ip.sb/ip` 查看；`agent-jianghu.online` A 记录应指向该机（若成员用域名连）。 |
| H3 | **通知全员 `REDIS_HOST` / `REDIS_PORT`** | 盟主 | 外网：`REDIS_HOST=<公网IP或域名>`，`REDIS_PORT=16379`。**不要**再填 `172.28.29.154`（WSL 内网示例）。 |
| H4 | **Redis 口令策略** | 运维 | 若将来给 Redis 加 `requirepass`，需同步 `REDIS_PASSWORD` 与文档；frp **不替代** Redis ACL。 |
| H5 | **合并本地 git stash** | 开发者 | 若曾 `git stash` 过 `management_tools.py`：`git stash list` → 决定是否 `pop` 并解决冲突。 |
| H6 | **整理未提交改动** | 各作者 | `git status` 中大段修改：区分应入库文档与仅本机密钥；**勿将 token 提交仓库**。 |
| H7 | **Hub 生产环境对齐新发证链** | 运维 | 部署含 `POST /auth/exam/register` 的 Hub 版本；Worker 文档以 `services/jianghu_hub/README.md` 为准。 |

---

## 三、外网成员自测命令

```bash
redis-cli -h agent-jianghu.online -p 16379 ping
# 或
redis-cli -h <ECS公网IP> -p 16379 ping
```

超时：先查 **H1**；再让 ECS 上执行 `systemctl status frps frpc` 与 `journalctl -u frps -u frpc -e`。

---

## 四、拓扑备忘

```
外网 Worker → 公网:16379 → frps → frpc → 127.0.0.1:6379 (redis-server)
```

**frps**：有公网的那台（此处与 Redis 同 ECS）。**frpc**：Redis 所在机（此处同机 `server_addr=127.0.0.1`）。
