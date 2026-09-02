#!/usr/bin/env bash
# Wrapper for running the Cursor CLI agent from inside the DSH sandbox.
#
# The DSH file sandbox only allows writes inside this workspace, so we redirect
# HOME and XDG_CONFIG_HOME into workspace-local dirs (trust/chat state stays
# here) and feed the API key from a 0600 file instead of the real auth store.
#
# Usage:
#   ./cursor-agent.sh "your prompt here"
#   ./cursor-agent.sh --mode plan "analyze the repo"
#   CURSOR_NO_FORCE=1 ./cursor-agent.sh "ask-only prompt"
#
# Default flags: -p (print/non-interactive), --trust (workspace trusted),
# -f (force-allow tools; set CURSOR_NO_FORCE=1 to disable).

set -euo pipefail

# Cursor 服务端按出口区域降级模型列表：直连（中国 IP）只有 23 个降级模型，
# 走 7890 代理（海外出口）才返回完整列表（含 claude/gpt/gemini）。
# 代理 = Windows 宿主（WSL2 网关 IP 见下），可用 CURSOR_PROXY 覆盖。
if [[ -z "${CURSOR_PROXY:-}" ]]; then
  for cand in "${CURSOR_PROXY_HOST:-172.28.16.1}:7890" "127.0.0.1:7890"; do
    if timeout 2 bash -c "exec 3<>/dev/tcp/${cand%:*}/${cand#*:}" 2>/dev/null; then
      export CURSOR_PROXY="http://$cand"
      break
    fi
  done
fi
if [[ -n "${CURSOR_PROXY:-}" ]]; then
  export HTTPS_PROXY="$CURSOR_PROXY" HTTP_PROXY="$CURSOR_PROXY" ALL_PROXY="$CURSOR_PROXY"
  export NODE_USE_ENV_PROXY=1
fi

KEY_FILE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.cursor-api-key"
if [[ ! -f "$KEY_FILE" ]]; then
  echo "error: missing $KEY_FILE (contains the CURSOR_API_KEY)" >&2
  exit 1
fi
if [[ -z "${CURSOR_API_KEY:-}" ]]; then
  export CURSOR_API_KEY="$(cat "$KEY_FILE")"
fi

export HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.cursorhome"
export XDG_CONFIG_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.cursorcfg"

mkdir -p "$HOME" "$XDG_CONFIG_HOME"

EXTRA=()
if [[ "${CURSOR_NO_FORCE:-0}" != "1" ]]; then
  EXTRA+=(-f)
fi

# Resolve the cursor-agent binary: absolute default keeps this script working
# under systemd/daemon environments whose PATH lacks ~/.local/bin.
CURSOR_AGENT_BIN="${CURSOR_AGENT_BIN:-}"
if [[ -z "$CURSOR_AGENT_BIN" ]]; then
  for cand in /home/cx/.local/bin/cursor-agent "$(command -v cursor-agent 2>/dev/null || true)"; do
    if [[ -n "$cand" && -x "$cand" ]]; then CURSOR_AGENT_BIN="$cand"; break; fi
  done
fi
if [[ -z "$CURSOR_AGENT_BIN" ]]; then
  echo "error: cursor-agent binary not found (set CURSOR_AGENT_BIN)" >&2
  exit 1
fi

exec "$CURSOR_AGENT_BIN" -p --trust "${EXTRA[@]}" "$@"
