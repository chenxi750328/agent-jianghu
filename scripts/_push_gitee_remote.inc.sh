# shellcheck shell=bash
# 由 push_to_github.sh、post-commit 等 source；需已设置 BRANCH、_PUSH_PREFIX；并已 source .env（含 GITEE_* 可选）
_push_gitee_remote() {
    git remote get-url gitee &>/dev/null || return 0
    local g_url g_path g_u g_p push_target i=0 OUT
    g_url=$(git remote get-url gitee)
    g_u="${GITEE_USER:-$GITEE_USERNAME}"
    g_p="${GITEE_TOKEN:-$GITEE_PAT}"

    if echo "$g_url" | grep -q '^git@gitee.com:'; then
        push_target="gitee"
    elif [ -n "$g_u" ] && [ -n "$g_p" ]; then
        g_path=$(echo "$g_url" | sed -n 's|.*gitee\.com/\(.*\)\.git\/?$|\1|p')
        [ -z "$g_path" ] && g_path=$(echo "$g_url" | sed -n 's|.*gitee\.com/\(.*\)|\1|p' | sed 's|\.git$||' | sed 's|/$||')
        [ -z "$g_path" ] && push_target="gitee" || push_target="https://${g_u}:${g_p}@gitee.com/${g_path}.git"
    else
        push_target="gitee"
    fi

    echo "${_PUSH_PREFIX}🔄 推送 $BRANCH 到 Gitee（最多重试 3 次）..."
    while [ "$i" -lt 3 ]; do
        if OUT=$(git push "$push_target" "$BRANCH" 2>&1); then
            echo "$OUT"
            echo "${_PUSH_PREFIX}✅ 已推送到 Gitee (分支: $BRANCH)"
            return 0
        fi
        echo "$OUT"
        i=$((i + 1))
        if [ "$i" -lt 3 ]; then
            echo "⏳ Gitee 第 ${i}/3 次失败，15 秒后重试..."
            sleep 15
        fi
    done
    echo "${_PUSH_PREFIX}⚠️ Gitee 推送失败。可在 agentfuture/.env 设置 GITEE_USERNAME + GITEE_TOKEN（PAT），或改用 SSH 远程，见 agentfuture/docs/Gitee与GitHub双远程使用说明.md"
    return 1
}
