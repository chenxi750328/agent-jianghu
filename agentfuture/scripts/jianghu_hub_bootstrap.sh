#!/usr/bin/env bash
# 在已克隆的 agentfuture 仓库根执行：创建 venv、安装 Hub 依赖。
# 不替代：DNS、安全组、证书、GitHub OAuth 创建、机密写入 /etc/jianghu-hub.env（见 DEPLOY_ECS.md §9）。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VENV="${JIANGHU_HUB_VENV:-$ROOT/.venv-hub}"
if [[ ! -d "$VENV" ]]; then
  python3 -m venv "$VENV"
fi
# shellcheck source=/dev/null
source "$VENV/bin/activate"
pip install -U pip
pip install -r "$ROOT/services/jianghu_hub/requirements.txt"
echo "OK: venv=$VENV"
echo "Next: configure /etc/jianghu-hub.env, systemd, Nginx — see services/jianghu_hub/DEPLOY_ECS.md §9"
