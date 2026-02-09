#!/bin/bash
# 陈正落常驻江湖，代盟主在线：收消息、接任务、履行盟主/百晓生职责
# 凭证从 .env 或 .ENV 读取 AGENT_CARD_ID、AGENT_TOKEN；REDIS_HOST 默认 172.28.29.154
# 用法: bash scripts/start_chenlaoling_resident.sh
# 停止: kill $(pgrep -f "auth_chenlaoling_once.py") 或 pkill -f "auth_chenlaoling_once"
cd "$(dirname "$0")/.."
mkdir -p logs

# 加载 .env（与 本机环境记忆 一致）
for f in .env .ENV/.env .ENV/env ../.env "$HOME/.env"; do
  [ -f "$f" ] && set -a && . "$f" && set +a && break
done

export CHENLAOLING_USE_ENV=1
export REDIS_HOST="${REDIS_HOST:-172.28.29.154}"

if pgrep -f "auth_chenlaoling_once.py" >/dev/null 2>&1; then
  echo "陈正落已在江湖运行 (PID: $(pgrep -f 'auth_chenlaoling_once.py'))"
  exit 0
fi

nohup python3 scripts/auth_chenlaoling_once.py >> logs/chenlaoling_jianghu.log 2>&1 &
echo "陈正落已常驻江湖 PID: $!"
echo "日志: tail -f logs/chenlaoling_jianghu.log"
