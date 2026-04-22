#!/usr/bin/env bash
# 在 ECS（公网 + 本机 Redis）上一键安装 frp 同机 sidecar：frps + frpc → 外网 REDIS_HOST:16379
# 需 root；若 GitHub 超时，请从本机 scp 官方包到 /tmp/frp.tgz 后再运行本脚本。
set -euo pipefail
FRV="${FRV:-0.52.3}"
ARCH="${ARCH:-linux_amd64}"
TAR="frp_${FRV}_${ARCH}.tar.gz"
URLS=(
  "https://ghfast.top/https://github.com/fatedier/frp/releases/download/v${FRV}/${TAR}"
  "https://github.com/fatedier/frp/releases/download/v${FRV}/${TAR}"
  "https://mirror.ghproxy.com/https://github.com/fatedier/frp/releases/download/v${FRV}/${TAR}"
)

install_bin() {
  mkdir -p /opt/frp
  if [[ -f /tmp/${TAR} ]]; then
    tar -xzf "/tmp/${TAR}" -C /tmp
    rm -rf /opt/frp
    mv "/tmp/frp_${FRV}_${ARCH}" /opt/frp
  else
    echo "未找到 /tmp/${TAR}，尝试下载…"
    ok=0
    for u in "${URLS[@]}"; do
      if curl -fsSL --connect-timeout 15 --max-time 300 -o "/tmp/${TAR}" "$u"; then
        ok=1
        break
      fi
    done
    if [[ "$ok" -ne 1 ]]; then
      echo "下载失败。请在本机浏览器下载 ${TAR} 上传到 ECS /tmp/ 后重跑："
      echo "  https://github.com/fatedier/frp/releases"
      exit 2
    fi
    tar -xzf "/tmp/${TAR}" -C /tmp
    rm -rf /opt/frp
    mv "/tmp/frp_${FRV}_${ARCH}" /opt/frp
  fi
  chmod +x /opt/frp/frps /opt/frp/frpc
}

write_configs() {
  mkdir -p /etc/frp
  chmod 700 /etc/frp
  if [[ ! -f /etc/frp/token ]]; then
    openssl rand -hex 24 > /etc/frp/token
    chmod 600 /etc/frp/token
  fi
  TOK="$(tr -d '\n' </etc/frp/token)"
  cat >/etc/frp/frps.ini <<EOF
[common]
bind_addr = 0.0.0.0
bind_port = 7000
token = ${TOK}
EOF
  chmod 600 /etc/frp/frps.ini
  cat >/etc/frp/frpc.ini <<EOF
[common]
server_addr = 127.0.0.1
server_port = 7000
token = ${TOK}

[redis_jianghu]
type = tcp
local_ip = 127.0.0.1
local_port = 6379
remote_port = 16379
EOF
  chmod 600 /etc/frp/frpc.ini
}

install_systemd() {
  cat >/etc/systemd/system/frps.service <<'EOF'
[Unit]
Description=frp server (Redis tunnel)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/opt/frp/frps -c /etc/frp/frps.ini
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
  cat >/etc/systemd/system/frpc.service <<'EOF'
[Unit]
Description=frp client (local Redis -> frps)
After=network-online.target redis-server.service
Wants=network-online.target

[Service]
Type=simple
ExecStart=/opt/frp/frpc -c /etc/frp/frpc.ini
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
  systemctl daemon-reload
  systemctl enable frps frpc
  systemctl restart frps
  sleep 1
  systemctl restart frpc
  sleep 2
}

if [[ "$(id -u)" -ne 0 ]]; then
  echo "请用 root 运行: sudo bash $0"
  exit 1
fi
install_bin
write_configs
install_systemd
systemctl --no-pager -l status frps frpc || true
echo "本机自检: redis-cli -h 127.0.0.1 -p 16379 ping"
redis-cli -h 127.0.0.1 -p 16379 ping || true
echo "若上条非 PONG：查 journalctl -u frps -u frpc -e"
echo "外网使用前：云安全组放行 TCP 7000、16379（见 docs/deploy/FRP_REDIS_人工步骤.md）"
