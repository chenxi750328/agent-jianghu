#!/bin/bash
# 启动 feishu-jh Cloudflare Tunnel（需与 config.yml 中 ingress 一致）
# 凭证默认在 root：/root/.cloudflared/；若 config 在别处可设 CLOUDFLARED_CONFIG
# 用法（通常需 root）: sudo bash scripts/start_cloudflared_feishu_tunnel.sh
set -e
cd "$(dirname "$0")/.."
mkdir -p logs

CFG="${CLOUDFLARED_CONFIG:-/root/.cloudflared/config.yml}"
if [ ! -f "$CFG" ]; then
  echo "找不到配置: $CFG （可 export CLOUDFLARED_CONFIG=你的config.yml）"
  exit 1
fi

if pgrep -f "tunnel run feishu-jh" >/dev/null 2>&1; then
  echo "cloudflared tunnel feishu-jh 已在运行 (PID: $(pgrep -f 'tunnel run feishu-jh'))"
  exit 0
fi

nohup cloudflared --config "$CFG" tunnel run feishu-jh >> logs/cloudflared_feishu_jh.log 2>&1 &
echo "cloudflared 已启动 PID: $!  配置: $CFG"
echo "日志: tail -f $(pwd)/logs/cloudflared_feishu_jh.log"
