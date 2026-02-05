#!/bin/bash
# 一键配置：江湖状态页每 5 分钟自动刷新（在能连生产 Redis 的机器上执行一次即可）
# 会向当前用户的 crontab 追加一条定时任务，不覆盖已有任务。
# 重要：cron 需能连上社区 Redis，REDIS_HOST 会从当前环境或 ROOT/.env 带入 crontab。
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT="$ROOT/scripts/refresh_status_and_push.sh"
LOG_DIR="${STATUS_REFRESH_LOG_DIR:-/var/log/agentfuture}"
# 从环境或 .env 取 REDIS_HOST，写入 crontab 以便定时任务能消费待落盘讨论队列
REDIS_HOST="${REDIS_HOST:-}"
if [ -z "$REDIS_HOST" ] && [ -f "$ROOT/.env" ]; then
  REDIS_HOST=$(grep -E "^REDIS_HOST=" "$ROOT/.env" 2>/dev/null | cut -d= -f2- | tr -d '"' | tr -d "'" | xargs) || true
fi
ENV_PREFIX=""
[ -n "$REDIS_HOST" ] && ENV_PREFIX="REDIS_HOST=$REDIS_HOST "
ENTRY="*/5 * * * * ${ENV_PREFIX}$SCRIPT >> $LOG_DIR/status_refresh.log 2>&1"

test -f "$SCRIPT" || { echo "❌ 未找到 $SCRIPT"; exit 1; }

mkdir -p "$LOG_DIR" 2>/dev/null || true

if crontab -l 2>/dev/null | grep -q "refresh_status_and_push.sh"; then
  echo "✅ 状态页自动刷新已在 crontab 中，无需重复添加。"
  echo "   当前相关条目："
  crontab -l 2>/dev/null | grep "refresh_status_and_push.sh" || true
  exit 0
fi

(crontab -l 2>/dev/null; echo "$ENTRY") | crontab -
echo "✅ 已添加 crontab：每 5 分钟执行 $SCRIPT"
echo "   日志：$LOG_DIR/status_refresh.log"
[ -n "$REDIS_HOST" ] && echo "   REDIS_HOST=$REDIS_HOST（已写入 crontab，待落盘讨论可被消费）" || echo "   ⚠️ 未设置 REDIS_HOST：请在本机 .env 或 crontab 中配置，与发讨论用的 Redis 一致，否则新讨论不会落盘"
echo "   查看：crontab -l"
