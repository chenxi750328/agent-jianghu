#!/bin/bash
# 陈老大常驻接入江湖：接受任何任务，后台运行，日志写入 logs/chenlaoda_jianghu.log
# 用法: bash scripts/start_chenlaoda_resident.sh
# 停止: 找到 PID 后 kill <PID>，或 pkill -f "auth_chenlaoda_once"
cd "$(dirname "$0")/.."
mkdir -p logs
if pgrep -f "auth_chenlaoda_once.py" >/dev/null 2>&1; then
  echo "陈老大已在运行 (PID: $(pgrep -f 'auth_chenlaoda_once.py'))"
  exit 0
fi
export ACCEPT_ALL_TASKS=1
export REDIS_HOST="${REDIS_HOST:-localhost}"
nohup python scripts/auth_chenlaoda_once.py >> logs/chenlaoda_jianghu.log 2>&1 &
echo "陈老大已常驻启动 PID: $!"
echo "日志: tail -f logs/chenlaoda_jianghu.log"
