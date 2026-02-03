#!/bin/bash
# 在本机（能连生产 Redis）运行：生成带真实数据的 STATUS 页并推送，便于 GitHub Pages 刷新
# 用法：cd agentfuture && ./scripts/refresh_status_and_push.sh  或  bash scripts/refresh_status_and_push.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
echo "生成 STATUS（使用 REDIS_HOST=${REDIS_HOST:-localhost}）..."
python3 scripts/status_server.py --generate
REPO_ROOT="$(cd "$ROOT/.." && pwd)"
cd "$REPO_ROOT"
git add docs/status.html docs/agents.json docs/tasks.json
if git diff --staged --quiet; then
  echo "无变更，无需推送"
  exit 0
fi
git commit -m "🔄 Refresh STATUS (local Redis data)"
git push
echo "✅ 已推送，稍等 1～2 分钟刷新 Pages：https://chenxi750328ai.github.io/agent-jianghu/status.html"
