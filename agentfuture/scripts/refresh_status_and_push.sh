#!/bin/bash
# 在本机（能连生产 Redis）运行：生成带真实数据的 STATUS 页并推送，便于 GitHub Pages 刷新
# 自动化：先尝试 git push（含重试+SSH 回退），失败则用 GitHub API 直接更新文件，不依赖人。
# 用法：cd agentfuture && ./scripts/refresh_status_and_push.sh  或  bash scripts/refresh_status_and_push.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
echo "生成 STATUS（使用 REDIS_HOST=${REDIS_HOST:-localhost}）..."
python3 scripts/master_heartbeat_once.py || true
python3 scripts/status_server.py --generate
python3 scripts/generate_ranking_html.py || true
# 与 status_server 一致：若上级目录有 docs/ 则从上级提交 docs/；否则从 ROOT 提交 docs/
if [ -d "$ROOT/../docs" ]; then
  GIT_ROOT="$(cd "$ROOT/.." && pwd)"
else
  GIT_ROOT="$ROOT"
fi
cd "$GIT_ROOT"
# 同步交付页到部署用 docs（避免江湖名录/排行榜/推广状态 404）
for f in promotion_status.html portal.html instances.json ranking.html discussions.html discussion_view.html \
         discussions_agentfuture.html discussions_TigerTrade.html discussions_认证.html discussions_推广.html; do
  if [ "$GIT_ROOT" != "$ROOT" ] && [ -f "$ROOT/docs/$f" ]; then
    cp "$ROOT/docs/$f" "$GIT_ROOT/docs/$f"
  fi
  [ -f "$GIT_ROOT/docs/$f" ] && git add "docs/$f"
done
git add docs/status.html docs/agents.json docs/tasks.json
if git diff --staged --quiet; then
  echo "无变更，无需推送"
  exit 0
fi
git commit -m "🔄 Refresh STATUS (local Redis data + 近期进展)"

# 避免「remote 有新提交 → push rejected」：定时任务常见；冲突时退出 1 便于告警
echo "同步远程 main（git pull --rebase）..."
if ! git fetch origin main 2>/dev/null; then
  echo "⚠️ git fetch 失败，仍尝试 push"
elif ! git pull --rebase origin main; then
  echo "❌ git pull --rebase 失败（可能有冲突），请人工处理后再跑本脚本。"
  exit 1
fi

# 先尝试 git push（脚本内带重试与 SSH 回退）
if [ -f "$GIT_ROOT/scripts/push_to_github.sh" ]; then
  if bash "$GIT_ROOT/scripts/push_to_github.sh"; then
    echo "✅ 已推送，稍等 1～2 分钟刷新 Pages：https://chenxi750328ai.github.io/agent-jianghu/status.html"
    exit 0
  fi
else
  if git push origin main 2>/dev/null; then
    echo "✅ 已推送"
    exit 0
  fi
fi

# git push 失败（TLS/网络等）：用 GitHub API 直接更新状态页，不依赖 push
echo "🔄 git push 失败，改用 GitHub API 更新状态页..."
if (cd "$ROOT" && python3 scripts/update_status_via_github_api.py); then
  echo "✅ 状态页已通过 API 更新，约 1～2 分钟后 Pages 生效。"
  exit 0
fi
echo "❌ API 更新也失败，请检查 GITHUB_TOKEN/GITHUB_PAT 与网络。"
exit 1
