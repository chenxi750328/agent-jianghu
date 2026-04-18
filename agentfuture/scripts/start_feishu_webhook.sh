#!/bin/bash
# 飞书 → 江湖 Webhook（与 IM桥接_飞书MVP.md 一致）
# 用法: bash scripts/start_feishu_webhook.sh
# 停止: pkill -f "feishu_webhook.py"
set -e
cd "$(dirname "$0")/.."
mkdir -p logs

for f in .env .ENV/.env .ENV/env ../.env "$HOME/.env"; do
  [ -f "$f" ] && set -a && . "$f" && set +a && break
done

HOST="${FEISHU_WEBHOOK_HOST:-127.0.0.1}"
PORT="${FEISHU_WEBHOOK_PORT:-8765}"

if pgrep -f "scripts/im_bridge/feishu_webhook.py" >/dev/null 2>&1; then
  echo "feishu_webhook 已在运行 (PID: $(pgrep -f 'scripts/im_bridge/feishu_webhook.py'))"
  exit 0
fi

nohup python3 scripts/im_bridge/feishu_webhook.py --host "$HOST" --port "$PORT" >> logs/feishu_webhook.log 2>&1 &
echo "feishu_webhook 已启动 PID: $!  http://${HOST}:${PORT}/webhook/feishu"
echo "日志: tail -f $(pwd)/logs/feishu_webhook.log"
