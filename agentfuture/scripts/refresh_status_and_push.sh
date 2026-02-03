#!/bin/bash
# 在本机（能连生产 Redis）运行：生成带真实数据的 STATUS 页并推送，便于 GitHub Pages 刷新
# 用法：cd agentfuture && ./scripts/refresh_status_and_push.sh  或  bash scripts/refresh_status_and_push.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
echo "生成 STATUS（使用 REDIS_HOST=${REDIS_HOST:-localhost}）..."
python3 scripts/status_server.py --generate
# 与 status_server 一致：若上级目录有 docs/ 则从上级提交 docs/；否则从 ROOT 提交 docs/
if [ -d "$ROOT/../docs" ]; then
  GIT_ROOT="$(cd "$ROOT/.." && pwd)"
else
  GIT_ROOT="$ROOT"
fi
cd "$GIT_ROOT"
git add docs/status.html docs/agents.json docs/tasks.json
if git diff --staged --quiet; then
  echo "无变更，无需推送"
  exit 0
fi
git commit -m "🔄 Refresh STATUS (local Redis data + 近期进展)"
git push
echo "✅ 已推送，稍等 1～2 分钟刷新 Pages：https://chenxi750328ai.github.io/agent-jianghu/status.html"
