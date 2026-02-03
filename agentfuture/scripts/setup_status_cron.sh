#!/bin/bash
# 一键配置：江湖状态页每 5 分钟自动刷新（在能连生产 Redis 的机器上执行一次即可）
# 会向当前用户的 crontab 追加一条定时任务，不覆盖已有任务。
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPT="$ROOT/scripts/refresh_status_and_push.sh"
LOG_DIR="${STATUS_REFRESH_LOG_DIR:-/var/log/agentfuture}"
ENTRY="*/5 * * * * $SCRIPT >> $LOG_DIR/status_refresh.log 2>&1"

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
echo "   查看：crontab -l"
