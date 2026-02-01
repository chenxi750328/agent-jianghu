#!/bin/bash
# Agent 自主推送脚本：从 .env 读取凭证并推送到 GitHub
# 兼容 GITHUB_USER/GITHUB_PAT 或 GITHUB_USERNAME/GITHUB_TOKEN

set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# 按优先级加载 .env
for ENV_FILE in "$ROOT/.env" "${HOME:-/home/cx}/.env" "$ROOT/agentfuture/.env"; do
    if [ -f "$ENV_FILE" ]; then
        set -a
        source "$ENV_FILE" 2>/dev/null || true
        set +a
        break
    fi
done

# 兼容多种变量名
USER="${GITHUB_USER:-$GITHUB_USERNAME}"
PAT="${GITHUB_PAT:-$GITHUB_TOKEN}"
BRANCH=$(git rev-parse --abbrev-ref HEAD)

if [ -n "$USER" ] && [ -n "$PAT" ]; then
    ORIGIN=$(git remote get-url origin 2>/dev/null)
    REPO=$(echo "$ORIGIN" | sed -n 's|.*github\.com/\([^/]*/[^/]*\)\.git|\1|p')
    [ -z "$REPO" ] && REPO="${USER}/agent-jianghu"
    PUSH_URL="https://${USER}:${PAT}@github.com/${REPO}.git"
    echo "🔄 推送 $BRANCH 到 GitHub..."
    if git push "$PUSH_URL" "$BRANCH" 2>&1; then
        echo "✅ 已推送到 GitHub (分支: $BRANCH)"
        exit 0
    fi
fi

# 回退：无凭证时尝试 origin
echo "🔄 尝试 git push origin $BRANCH..."
if git push origin "$BRANCH" 2>&1; then
    echo "✅ 已推送"
    exit 0
fi

echo "⚠️ 推送失败。请在 ~/.env 配置 GITHUB_USER/GITHUB_PAT 或 GITHUB_USERNAME/GITHUB_TOKEN"
exit 1
