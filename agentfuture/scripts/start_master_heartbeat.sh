#!/bin/bash
# 启动盟主心跳常驻
# 用法: ./start_master_heartbeat.sh  或  bash start_master_heartbeat.sh

cd "$(dirname "$0")/.."
LOG="/tmp/master_heartbeat.log"
PID="/tmp/master_heartbeat.pid"

# 先停止旧的
if [ -f "$PID" ]; then
  old_pid=$(cat "$PID")
  kill "$old_pid" 2>/dev/null && echo "已停止旧进程 $old_pid"
fi

nohup python3 scripts/master_heartbeat_daemon.py >> "$LOG" 2>&1 &
echo $! > "$PID"
echo "🏮 盟主心跳已启动，PID: $(cat $PID)"
echo "   日志: $LOG"
echo "   停止: kill \$(cat $PID)"
