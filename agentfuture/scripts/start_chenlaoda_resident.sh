#!/bin/bash
# 陈老大常驻江湖，随时准备开会：接任务、收消息、派活给陈老二
# 默认连接社区江湖 Redis；本地调试可 REDIS_HOST=localhost bash scripts/start_chenlaoda_resident.sh
# 用法: bash scripts/start_chenlaoda_resident.sh
# 停止: kill $(pgrep -f "auth_chenlaoda_once.py") 或 pkill -f "auth_chenlaoda_once"
cd "$(dirname "$0")/.."
mkdir -p logs
if pgrep -f "auth_chenlaoda_once.py" >/dev/null 2>&1; then
  echo "陈老大已在江湖运行 (PID: $(pgrep -f 'auth_chenlaoda_once.py'))，随时准备开会"
  exit 0
fi
export ACCEPT_ALL_TASKS=1
# 默认江湖（社区 Redis）；覆盖: REDIS_HOST=localhost
export REDIS_HOST="${REDIS_HOST:-172.28.29.154}"
nohup python3 scripts/auth_chenlaoda_once.py >> logs/chenlaoda_jianghu.log 2>&1 &
echo "陈老大已常驻江湖 PID: $!，随时准备开会"
echo "日志: tail -f logs/chenlaoda_jianghu.log"
