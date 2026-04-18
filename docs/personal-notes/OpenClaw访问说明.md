# OpenClaw 访问说明（WSL 安装时）

OpenClaw 安装在 **WSL** 内，Gateway 默认监听 `127.0.0.1:18789`。以下说明如何在三种场景下访问。

---

## 1. 在 Windows 主机上访问

- **控制台（推荐先试）**  
  在 Windows 浏览器地址栏输入：  
  **http://localhost:18789/**  
  Windows 10/11 通常会把 `localhost` 转发到 WSL，若 Gateway 在 WSL 里监听 18789，一般可直接打开。

- **若 localhost 打不开**  
  1. 在 WSL 里查本机 IP：`hostname -I | awk '{print $1}'`（例如 `172.x.x.x`）  
  2. 在 Windows 浏览器访问：**http://&lt;WSL的IP&gt;:18789/**  
  注意：当前 Gateway 默认只绑定 `127.0.0.1`（loopback），若需从 Windows 用 IP 访问，需在 WSL 里改绑到 `0.0.0.0` 后重启：
  ```bash
  openclaw gateway --port 18789 --bind 0.0.0.0
  ```
  （具体是否支持 `--bind` 以 `openclaw gateway --help` 为准；若无此参数，需在配置里设置 bind。）

- **WebSocket（给 SDK/脚本用）**  
  - 能访问控制台时，一般也可用：`ws://localhost:18789/gateway`  
  - 用 WSL IP 时：`ws://<WSL的IP>:18789/gateway`  
  认证 token 与在 WSL 内一致（如已设 `gateway.auth.token`，连接时带上该 token）。

---

## 2. 在 WSL 内访问

- **控制台**  
  - 浏览器：**http://127.0.0.1:18789/** 或 **http://localhost:18789/**  
  - 或终端执行：`openclaw dashboard`

- **WebSocket（本机脚本/SDK）**  
  - 地址：**ws://127.0.0.1:18789/gateway**  
  - 若配置了 token，连接时需带上（如 openclaw-sdk 的 `gateway_token` 参数）。

- **检查是否在听**  
  ```bash
  openclaw gateway status
  curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:18789/
  ```

---

## 3. 在 AI Agent 里访问（代码/SDK）

- **前提**  
  - OpenClaw Gateway 已启动（在 WSL 或本机）。  
  - Agent 运行位置与 Gateway 的网络要通：  
    - Agent 在 **本机/WSL**：用 `ws://127.0.0.1:18789/gateway`  
    - Agent 在 **Windows 进程**（如 VS Code 插件）：用 `ws://localhost:18789/gateway`（若 Windows→WSL localhost 已转发）或 `ws://<WSL的IP>:18789/gateway`  
    - Agent 在 **远程机**：需 Gateway 绑定 `0.0.0.0` 或做端口转发/隧道，并用对应 host:port。

- **Python（openclaw-sdk）**  
  ```python
  from openclaw_sdk import OpenClawClient

  # 默认连 ws://127.0.0.1:18789/gateway
  async with OpenClawClient.connect(
      gateway_url="ws://127.0.0.1:18789/gateway",  # 或 ws://localhost:18789/gateway
      gateway_token="openclaw-local-dev"           # 与 WSL 里配置的 token 一致
  ) as client:
      # 使用 client 调用 agent 等
  ```

- **从 Windows 上运行的 Agent**  
  若 Gateway 只在 WSL 监听且未改 bind，Windows 侧一般用 `localhost` 或 WSL IP；token 与 WSL 内相同。

---

## 小结

| 场景           | 控制台 URL                    | WebSocket URL                    |
|----------------|-------------------------------|-----------------------------------|
| Windows 浏览器 | http://localhost:18789/      | ws://localhost:18789/gateway     |
| WSL 内         | http://127.0.0.1:18789/      | ws://127.0.0.1:18789/gateway     |
| AI Agent 本机  | 同上，视进程在 WSL 还是 Windows | 同上，需加 gateway_token 若已配置 |

认证 token 若已在 WSL 中设置（如 `gateway.auth.token`），所有通过 WebSocket 连接的客户端（含 AI Agent）使用同一 token 即可。
