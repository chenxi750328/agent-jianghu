#!/bin/bash
# 为「定时提醒保存记忆」安装 cron：每 5 分钟执行一次 remind_save_memory.py。
# 用法：在 agentfuture 仓库根目录执行 ./scripts/setup_memory_reminder_cron.sh
# 会向 crontab 追加一条（若已存在则跳过）。
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENTRY="*/5 * * * * cd $ROOT && python3 scripts/remind_save_memory.py"
if crontab -l 2>/dev/null | grep -q "remind_save_memory.py"; then
  echo "已存在 remind_save_memory 定时任务，跳过。"
else
  (crontab -l 2>/dev/null; echo "$ENTRY") | crontab -
  echo "已添加：每 5 分钟执行 remind_save_memory.py"
fi
