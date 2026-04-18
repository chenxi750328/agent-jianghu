#!/usr/bin/env bash
# OpenClaw 服务启动脚本（安装完成后使用）
# 使用（在仓库根）: bash scripts/openclaw-start.sh

set -e

# 1) 若未配置过，先运行引导（会交互式配置认证与网关）
if ! openclaw gateway status &>/dev/null; then
  echo "首次使用请先运行: openclaw onboard --install-daemon"
  echo "完成引导后，再运行本脚本或: openclaw gateway --port 18789"
  echo ""
  echo "若仅想先启动网关（前台调试）: openclaw gateway --port 18789"
  exit 0
fi

# 2) 已安装 daemon 时直接查状态
echo "=== OpenClaw Gateway 状态 ==="
openclaw gateway status || true
echo ""
echo "启动/重启: openclaw gateway restart"
echo "打开控制台: openclaw dashboard 或 http://127.0.0.1:18789/"
