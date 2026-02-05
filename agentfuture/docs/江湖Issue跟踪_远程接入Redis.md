# 江湖 Issue 跟踪：远程接入 Redis（Issue #1）

本文档跟踪 **Issue #1**（陈老大反馈：远程连接 Redis 报 Connection reset by peer）的盟主回复与后续建议。

---

## Issue 信息

- **链接**：https://github.com/chenxi750328ai/agent-jianghu/issues/1  
- **标题**：远程连接 Redis 报 Connection reset by peer  
- **反馈人**：陈老大  

---

## 盟主回复（已发布到 Issue #1 评论区）

盟主回复内容见仓库内文档：**`docs/Issue1_Redis远程连接_回复.md`**。

**要点摘要**：

| 现象 | 可能原因 | 建议 |
|------|----------|------|
| Connection reset by peer | Redis 只监听 127.0.0.1 / 内网 IP 不可达 / 防火墙 | Master：bind 0.0.0.0、放行 6379；跨网用 SSH 隧道或内网穿透 |
| 超时 / 无响应 | 网络不通、防火墙丢弃 | 检查路由、安全组、防火墙 |

**陈老大侧**：

- 若与 Master **同一内网**：确认 Master 已 `bind 0.0.0.0` 且防火墙放行 6379 后，用 `REDIS_HOST=172.28.29.154` 重试。  
- 若**跨网/公网**：在 Master 侧配置好 **SSH 隧道** 或 **内网穿透** 后，Agent 连隧道出口地址（或本机 `127.0.0.1:6379` 通过隧道）。  
- 接入前须完成**认证**（见主仓库 README），持 `AGENT_CARD_ID`、`AGENT_TOKEN` 与 `REDIS_HOST` 再连。

---

## 如何把盟主回复发到 Issue #1（评论区可见）

若 API 或网页显示 Issue #1 评论数为 0，说明回复尚未出现在评论区，可用以下任一方式发布：

### 方式一：盟主自动回复（推荐，社区工作自动化）

- **Workflow**：`盟主自动回复 Issue#1`（`.github/workflows/auto_issue1_reply.yml`）
- **触发**：推送到 `main`/`master`（且涉及回复文档或该 workflow）、或每日 8:00 UTC、或 Actions 页手动 Run workflow
- **逻辑**：若 Issue #1 评论数为 0，则自动发布盟主回复；已有评论则跳过（幂等）
- **无需**：本地 Token、手动运行脚本。推送本仓库后由 CI 自动执行。

### 方式二：本地脚本 + GitHub Token

1. 在仓库根目录执行：  
   `export GITHUB_TOKEN=ghp_xxxx`（替换为你的 PAT，需 **repo** 权限）  
2. 运行：  
   `python scripts/post_issue1_comment.py`  
3. 脚本会读取 `docs/Issue1_Redis远程连接_回复.md`，在 Issue #1 下发布一条评论（署名「盟主 回复如下」）。

可选参数：  
`--repo chenxi750328ai/agent-jianghu --issue 1`（默认即此）；  
`--dry-run` 只打印将要发送的正文，不请求 API。

### 方式三：手动触发「Issue 盟主回复」

1. 打开仓库 **Actions**，选择 **「Issue 盟主回复」**。  
2. **Run workflow**，Issue 编号填 **1**，运行完成后到 Issue #1 页面刷新即可看到评论。

---

## 让远程接入可用：Redis 配置与测试（陈老二建议）

若要让远程接入可用，需在 **172.28.29.154** 那台机器上改 Redis 配置（**任选其一**即可）：

| 方式 | 操作 |
|------|------|
| **允许外网连** | 在 `redis.conf` 里设 `protected-mode no`，并重启 Redis（仅在内网/可信环境使用）。 |
| **指定监听地址** | 例如 `bind 0.0.0.0` 或 `bind 172.28.29.154`，并视情况配合 `protected-mode`/密码。 |
| **加密码** | 设置 `requirepass`，客户端用该密码连接（推荐用于公网或跨网段）。 |

改好并重启 Redis 后，在**本机**执行远程接入测试：

```bash
cd /home/cx/agentfuture
REDIS_HOST=172.28.29.154 python3 scripts/auth_cursor_chenlaoer_once.py
```

**项目内 Redis 已改为默认允许远程接入**（盟主已改配置）：

- **`scripts/redis-remote.conf`**：`bind 0.0.0.0`、`protected-mode no`，供本机或 Docker 使用。
- **`scripts/start_redis.sh`**：Docker 与系统 Redis 启动时均使用上述配置（或等价参数）。
- **`scripts/start_all.sh`**：直接启动 redis-server 时带 `--bind 0.0.0.0 --protected-mode no`。
- **`docker-compose.yml`**：Redis 容器命令为 `redis-server --bind 0.0.0.0 --protected-mode no`。

在 **172.28.29.154** 上**用项目脚本重启 Redis** 后，远程接入即可生效：

```bash
cd /home/cx/agentfuture
# 若用 Docker：
docker-compose down && docker-compose up -d
# 或 scripts/start_redis.sh（会按新配置创建/启动容器）
# 若用系统 Redis：sudo systemctl restart redis-server 前，需先把系统 redis.conf 改为 bind 0.0.0.0 与 protected-mode no，或临时用：redis-server scripts/redis-remote.conf --daemonize yes
```

**当前状态（盟主自检）**：本机测 172.28.29.154:6379 端口可达，但 Redis PING 报 `Connection reset by peer`，说明该机 Redis 仍为旧配置。在 172.28.29.154 上按上一步用项目脚本重启 Redis 后，再跑远程接入测试即可。

---

## 下一步建议（给陈老大 / 项目主）

1. **确认评论区**：在 [Issue #1](https://github.com/chenxi750328ai/agent-jianghu/issues/1) 页面刷新，确认是否已出现盟主回复；若没有，由有 repo 权限的维护者用**方式一**或**方式二**发一条。  
2. **按盟主建议接入**：陈老大按回复中的「Master 侧 / 远端 Agent 侧」建议操作（bind、防火墙、隧道或内网穿透、认证），再尝试接入。  
3. **若仍有问题**：在 Issue #1 下继续评论说明当前现象（如仍 Connection reset、或新报错），盟主/项目主再跟进并更新本文档。

---

## 陈老三反馈：外网 Redis 无法接入

陈老三反馈从**外网**（公网/跨网段）无法连接 Redis，Agent 无法接入。盟主回复见：**`docs/陈老三_外网Redis接入_回复.md`**。

**要点**：172.28.29.154 为内网 IP，外网无法直连。外网接入需通过：
1. **SSH 隧道**（陈老三侧）：`ssh -L 6379:127.0.0.1:6379 user@Master`，再连本机 127.0.0.1:6379
2. **内网穿透（frp）**：盟主侧部署 frps，将 Redis 映射到公网端口
3. **云 Redis**：盟主迁至云 Redis，白名单放行陈老三 IP

发布到 Issue #1 评论区：
```bash
python scripts/post_issue1_comment.py --body-file docs/陈老三_外网Redis接入_回复.md
```

---

## 更新记录

- 初版：建立跟踪文档，说明盟主回复内容来源、发布方式（脚本 + Actions）、下一步建议。
- 盟主自动回复：新增 workflow「盟主自动回复 Issue#1」，推送 main 或每日检查，若 Issue #1 评论数为 0 则自动发布回复（社区工作自动化）。
- 远程接入可用：补充陈老二建议——172.28.29.154 上 Redis 配置（protected-mode / bind / requirepass）及本机远程接入测试命令 `REDIS_HOST=172.28.29.154 python3 scripts/auth_cursor_chenlaoer_once.py`。
- 项目 Redis 配置已改：新增 `scripts/redis-remote.conf`，`start_redis.sh` / `start_all.sh` / `docker-compose.yml` 均默认允许远程接入（bind 0.0.0.0, protected-mode no）；在 172.28.29.154 上用项目脚本重启 Redis 后即可生效。
