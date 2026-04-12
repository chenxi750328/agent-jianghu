#!/bin/bash
# Agent 自主推送脚本：从 .env 读凭证，默认 **GitHub（origin）+ Gitee（gitee）双推**（若存在 gitee 远程）。
# 兼容 GITHUB_USER/GITHUB_PAT 或 GITHUB_USERNAME/GITHUB_TOKEN；Gitee 可选 GITEE_USERNAME + GITEE_TOKEN（或 GITEE_PAT）。
# 注意：推送在慢网络下可能需要 1～2 分钟，请勿提前中断；若在无外网环境运行会卡住，需在本机终端执行。
# 可选：在 .env 中设置 JIANGHU_AGENT_NAME=陈正落（等），推送日志会带 ［陈正落］ 前缀；未设则用 git config user.name。

set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# 依次加载所有存在的 .env（勿在第一个文件后 break：根 .env 常无 GITHUB_*，凭证在 agentfuture/.env）
for _env in "${ENV_FILE:-}" "$ROOT/.env" "$ROOT/agentfuture/.env" "${HOME}/.env"; do
    if [ -n "$_env" ] && [ -f "$_env" ]; then
        set -a
        source "$_env" 2>/dev/null || true
        set +a
    fi
done

# 兼容多种变量名（江湖认证常用 chenxi750328）
USER="${GITHUB_USER:-$GITHUB_USERNAME}"
PAT="${GITHUB_PAT:-$GITHUB_TOKEN}"
BRANCH=$(git rev-parse --abbrev-ref HEAD)

ORIGIN=$(git remote get-url origin 2>/dev/null)
REPO=$(echo "$ORIGIN" | sed -n 's|.*github\.com/\([^/]*/[^/]*\)\.git|\1|p')
[ -z "$REPO" ] && REPO="${USER:-}/agent-jianghu"

# 主号：origin 为 chenxi750328ai/* 且已配置 CHENXI750328AI_GITHUB_PAT 时，用主号推送（避免 403）
if echo "$REPO" | grep -q '^chenxi750328ai/' && [ -n "${CHENXI750328AI_GITHUB_PAT:-}" ]; then
    USER="${CHENXI750328AI_GITHUB_USER:-chenxi750328ai}"
    PAT="$CHENXI750328AI_GITHUB_PAT"
fi

# 推送日志中显示作者/Agent：优先 JIANGHU_AGENT_NAME（如写入 agentfuture/.env），否则 git user.name
_PUSH_BY="${JIANGHU_AGENT_NAME:-$(git config user.name 2>/dev/null || true)}"
_PUSH_PREFIX=""
[ -n "$_PUSH_BY" ] && _PUSH_PREFIX="［${_PUSH_BY}］ "

# shellcheck source=/dev/null
source "$ROOT/scripts/_push_gitee_remote.inc.sh"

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

_github_done_ok=0
if [ -n "$USER" ] && [ -n "$PAT" ]; then
    PUSH_URL="https://${USER}:${PAT}@github.com/${REPO}.git"
    echo "${_PUSH_PREFIX}🔄 推送 $BRANCH 到 GitHub（最多重试 3 次）..."
    if _do_push "$PUSH_URL"; then
        echo "${_PUSH_PREFIX}✅ 已推送到 GitHub (分支: $BRANCH)"
        _github_done_ok=1
    elif echo "$OUT" | grep -q "Connection timed out\|Failed to connect\|GnuTLS\|TLS"; then
        echo "${_PUSH_PREFIX}⚠️ HTTPS 推送多次失败（TLS/网络）。尝试改用 SSH..."
        SSH_URL="git@github.com:${REPO}.git"
        if OUT=$(git push "$SSH_URL" "$BRANCH" 2>&1); then
            echo "$OUT"
            echo "${_PUSH_PREFIX}✅ 已通过 SSH 推送到 GitHub"
            _github_done_ok=1
        fi
    fi
fi

if [ "$_github_done_ok" -eq 0 ]; then
    echo "${_PUSH_PREFIX}🔄 尝试 git push origin $BRANCH..."
    if OUT=$(git push origin "$BRANCH" 2>&1); then
        if echo "$OUT" | grep -q "Everything up-to-date"; then
            echo "${_PUSH_PREFIX}✅ GitHub 远程已是最新（无新提交需推送，或此前已推送成功）"
        else
            echo "$OUT"
            echo "${_PUSH_PREFIX}✅ 已推送到 GitHub (origin)"
        fi
        _github_done_ok=1
    fi
fi

if [ "$_github_done_ok" -eq 1 ]; then
    if _push_gitee_remote; then
        exit 0
    fi
    exit 1
fi

echo "${OUT:-}"
echo "${_PUSH_PREFIX}⚠️ GitHub 推送失败。可改用 API 更新状态页：cd agentfuture && python3 scripts/update_status_via_github_api.py"
exit 1
