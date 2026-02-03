#!/bin/bash
# Agent 自主推送脚本：从 .env 读取凭证并推送到 GitHub
# 兼容 GITHUB_USER/GITHUB_PAT 或 GITHUB_USERNAME/GITHUB_TOKEN
# 注意：推送在慢网络下可能需要 1～2 分钟，请勿提前中断；若在无外网环境运行会卡住，需在本机终端执行。

set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# 按优先级加载 .env（ENV_FILE 环境变量可指定路径，否则尝试仓库根、$HOME、agentfuture）
for _env in "${ENV_FILE:-}" "$ROOT/.env" "${HOME}/.env" "$ROOT/agentfuture/.env"; do
    if [ -n "$_env" ] && [ -f "$_env" ]; then
        set -a
        source "$_env" 2>/dev/null || true
        set +a
        break
    fi
done

# 兼容多种变量名
USER="${GITHUB_USER:-$GITHUB_USERNAME}"
PAT="${GITHUB_PAT:-$GITHUB_TOKEN}"
BRANCH=$(git rev-parse --abbrev-ref HEAD)

ORIGIN=$(git remote get-url origin 2>/dev/null)
REPO=$(echo "$ORIGIN" | sed -n 's|.*github\.com/\([^/]*/[^/]*\)\.git|\1|p')
[ -z "$REPO" ] && REPO="${USER:-}/agent-jianghu"

# 带重试的推送（TLS/网络不稳定时多试几次）
_do_push() {
    local url="$1"
    local retries="${2:-3}"
    local i=0
    while [ "$i" -lt "$retries" ]; do
        if OUT=$(git push "$url" "$BRANCH" 2>&1); then
            echo "$OUT"
            return 0
        fi
        echo "$OUT"
        i=$((i+1))
        if [ "$i" -lt "$retries" ]; then
            echo "⏳ 第 ${i}/${retries} 次失败，15 秒后重试..."
            sleep 15
        fi
    done
    return 1
}

if [ -n "$USER" ] && [ -n "$PAT" ]; then
    PUSH_URL="https://${USER}:${PAT}@github.com/${REPO}.git"
    echo "🔄 推送 $BRANCH 到 GitHub（最多重试 3 次）..."
    if _do_push "$PUSH_URL"; then
        echo "✅ 已推送到 GitHub (分支: $BRANCH)"
        exit 0
    fi
    if echo "$OUT" | grep -q "Connection timed out\|Failed to connect\|GnuTLS\|TLS"; then
        echo "⚠️ HTTPS 推送多次失败（TLS/网络）。尝试改用 SSH..."
        SSH_URL="git@github.com:${REPO}.git"
        if git push "$SSH_URL" "$BRANCH" 2>&1; then
            echo "✅ 已通过 SSH 推送"
            exit 0
        fi
    fi
fi

# 回退：无凭证或带凭证推送失败时尝试 origin
echo "🔄 尝试 git push origin $BRANCH..."
if OUT=$(git push origin "$BRANCH" 2>&1); then
    if echo "$OUT" | grep -q "Everything up-to-date"; then
        echo "✅ 远程已是最新（无新提交需推送，或此前已推送成功）"
    else
        echo "✅ 已推送"
    fi
    exit 0
fi

echo "$OUT"
echo "⚠️ 推送失败。可改用 API 更新状态页：cd agentfuture && python3 scripts/update_status_via_github_api.py"
exit 1
