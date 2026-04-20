#!/bin/bash
# 在 ECS 服务器上用 Docker 启动江湖用 Redis（单实例，持久化 AOF）
#
# 使用前：
#   export REDIS_PASSWORD='强密码'   # 必设；勿写入仓库、勿贴聊天
# 可选：
#   export REDIS_CONTAINER_NAME=agentfuture-redis
#   export REDIS_IMAGE=redis:7-alpine
#
# 安全组：仅放行需要访问 Redis 的来源（优先同 VPC 网段，避免对 0.0.0.0/0 开放 6379）。
#
# 本机验证：redis-cli -h 127.0.0.1 -p 6379 -a "$REDIS_PASSWORD" ping
#
set -euo pipefail
NAME="${REDIS_CONTAINER_NAME:-agentfuture-redis}"
IMG="${REDIS_IMAGE:-redis:7-alpine}"
PASS="${REDIS_PASSWORD:-}"

if [ -z "$PASS" ]; then
  echo "错误：请先 export REDIS_PASSWORD='你的强密码' 再执行本脚本。" >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "未检测到 docker，请先安装 Docker 或使用系统包安装 redis-server。" >&2
  exit 1
fi

docker rm -f "$NAME" 2>/dev/null || true
docker pull "$IMG" >/dev/null
docker run -d \
  --name "$NAME" \
  --restart unless-stopped \
  -p 6379:6379 \
  "$IMG" \
  redis-server \
  --bind 0.0.0.0 \
  --requirepass "$PASS" \
  --appendonly yes \
  --maxmemory-policy noeviction

echo "已启动容器: $NAME（镜像 $IMG）"
echo "测试: redis-cli -h 127.0.0.1 -p 6379 -a '<密码>' ping"
