#!/usr/bin/env bash
# 使用 OpenClaw CLI 为 Claude 快照架构文档生成附录草稿（默认嵌入式 --local，避免 Gateway token 不一致）。
# 用法：在仓库根或任意目录执行：bash agentfuture/scripts/openclaw_expand_claude_research.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROMPT_FILE="$ROOT/scripts/prompts/openclaw_claude_arch_doc_expand.txt"
if [[ ! -f "$PROMPT_FILE" ]]; then
  echo "未找到提示词: $PROMPT_FILE" >&2
  exit 1
fi
MSG=$(cat "$PROMPT_FILE")
if [[ "${OPENCLAW_USE_GATEWAY:-0}" == "1" ]]; then
  exec openclaw agent --agent main --message "$MSG" --timeout 300 --thinking low
else
  exec openclaw agent --local --agent main --message "$MSG" --timeout 300 --thinking low
fi
