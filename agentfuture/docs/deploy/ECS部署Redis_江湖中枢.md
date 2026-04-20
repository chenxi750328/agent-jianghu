# ECS 服务器上部署 Redis（江湖中枢）

## 目标

在 **ECS 服务器** 上跑一个 **带密码的 Redis**，供 **同机飞书桥 / 常驻 Agent** 以及（按需）**同 VPC 其它机器** 使用 `REDIS_HOST` 连接。

## 前置

- ECS 已安装 **Docker**。
- 阿里云安全组：**6379** 仅对 **需要访问的来源** 放行（推荐 **仅 VPC 网段** 或 **指定安全组**；避免对公网 `0.0.0.0/0` 裸开 6379）。

## 启动

在 ECS 上（SSH 登录后）：

```bash
cd /path/to/agentfuture   # 克隆或同步后的仓库路径
export REDIS_PASSWORD='你的强密码'
bash scripts/deploy/ecs_redis_docker.sh
```

本机验证：

```bash
redis-cli -h 127.0.0.1 -p 6379 -a "$REDIS_PASSWORD" ping
# 应返回 PONG
```

## 应用侧环境变量

在同一台 ECS 上跑 `feishu_webhook`、`discussion_ingest`、`jianghu_to_feishu`、`send_discussion` 等时，在 **`agentfuture/.env`**（勿提交）建议：

```bash
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_PASSWORD=与 ecs_redis_docker.sh 中一致的强密码
```

已支持 **`REDIS_PASSWORD` / `REDIS_PORT`** 的脚本（本会话已对齐）：`send_discussion.py`、`discussion_ingest.py`、`jianghu_to_feishu.py`。其它脚本若仍无密码参数，需逐步补全或依赖 **仅 VPC 访问 + 安全组**。

## 家里服务器如何连 ECS Redis

- **不推荐**把 **6379 对公网 0.0.0.0/0 放开** 仅靠密码。
- 更稳妥：**Tailscale / frp / 仅同 VPC** 访问；公网场景优先 **阿里云 Tair** 并开启 **TLS + ACL**。

## 与仓库内 `start_redis.sh` 的关系

- `scripts/start_redis.sh` 偏 **本机/开发** 一键起 Redis（含 Docker 无密码宽绑定示例）。
- **ECS 生产**请优先用 **`scripts/deploy/ecs_redis_docker.sh`**（**强制密码**）。
