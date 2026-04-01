# OpenClaw CLI 使用 Remote Gateway（解决 18789 token 不一致）

> **场景**：本机 **18789** 已被其他进程占用，或 WebSocket 返回 `gateway token mismatch`，而你在 **另一端口**（如 **18790**）用与配置一致的 token 前台启动了 Gateway：  
> `openclaw gateway run --port 18790 --token openclaw-local-dev`  
> 此时希望 **`openclaw agent`（非 `--local`）** 连到 **18790**。

---

## 配置要点（`~/.openclaw/openclaw.json`）

OpenClaw 配置 schema 中 **`gateway.remote`** 含字段：

- **`url`**（string）：例如 `ws://127.0.0.1:18790/gateway`
- **`token`**（string）：须与**远端 Gateway 启动时**使用的 token 一致（通常与 `gateway.auth.token` 相同，如 `openclaw-local-dev`）

同时需将 **`gateway.mode`** 设为 **`remote`**，CLI 才会把 `Gateway target` 指向上述 `url`（以实际 CLI 版本为准；改前建议 `openclaw config validate` 或 `openclaw doctor`）。

### 非交互示例（请自行核对后再执行）

```bash
# 先 dry-run（若 CLI 支持）
openclaw config set gateway.mode remote --dry-run 2>/dev/null || true

openclaw config set gateway.mode remote --strict-json
openclaw config set gateway.remote.url "ws://127.0.0.1:18790/gateway" --strict-json
openclaw config set gateway.remote.token "openclaw-local-dev" --strict-json
```

恢复本机自启 Gateway 时，把 **`gateway.mode`** 改回 **`local`**，并视情况 **unset** `gateway.remote.*`，避免 CLI 一直指向已关闭的 18790。

---

## 与嵌入式模式对比

| 方式 | 命令 | 说明 |
|------|------|------|
| 嵌入式 | `openclaw agent --local ...` | 不经过 Gateway RPC，直接用本机模型配置；适合 Gateway 不可用或仅扩写文档。 |
| Remote | `openclaw agent ...`（无 `--local`） | 连 `gateway.remote.url`；适合要用控制台、多客户端统一会话时。 |

仓库脚本 **`agentfuture/scripts/openclaw_expand_claude_research.sh`** 默认使用 **`--local`**，避免在未改配置时误连 18789。

---

*陈正落例行补充 · 与 [Claude_Code_源码快照_架构与流程分析](research/Claude_Code_源码快照_架构与流程分析.md) §9 一致*
