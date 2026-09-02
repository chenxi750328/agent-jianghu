# Cursor CLI → DeepSeek Harness Provider 集成

把本机 WSL Cursor CLI（cursor-agent）包装成 OpenAI 兼容端点，注册进 DSH 的
`llm-pi-ai` provider 目录，Web 模型列表直接可选（Grok/Composer/Kimi/GLM 等）。

## 架构

```
DSH Web (3080) → ctx.llm (dsh-llm-pi-ai)
   └─ providers.cursor → http://127.0.0.1:45200/v1  (cursor-gateway.js v2, systemd 常驻)
        └─ spawn cursor-agent -p --output-format stream-json --stream-partial-output
             │    （warm 轮带 --resume <chatId>，只发增量）
             └─ Cursor API (api2.cursor.sh, key 在 .cursor-api-key)
```

## v2：常驻 + 热启动 + 会话/上下文管理

- **常驻**：systemd user unit `cursor-gateway.service`（Restart=always，开机自启）
- **会话保持**：网关把 DSH 会话映射到 cursor 服务端 chatId，持久化在
  `~/.dsh/cursor-gateway-state.json`（LRU 100 条 / 7 天过期）
- **会话 key** = `sha1(system + 首条 user + model)`：同一 DSH 会话的后续轮命中同一映射，
  换模型/换会话自动分流
- **热启动**：warm 轮 `--resume <chatId>` + 只发最后一条 user（增量），跳过全量 prefill。
  实测 cold 28.2s → warm 11.8s（-58%），上下文延续（记得首轮信息）
- **串行化**：同 key 请求排队，避免 cursor resume 交错
- **容错**：resume 失效（服务端会话过期）自动回退 cold 重建
- **记忆归属**：对话历史由 DSH 会话层持久化（~/.dsh/sessions）；长期记忆由 AG preset
  机制管理（MEMORY.md，AG 自己读写）；网关只做 KV/会话复用，不承担语义记忆

## 文件

| 文件 | 作用 |
|---|---|
| `cursor-agent.sh` | 沙箱包装：HOME/XDG 重定向 + key 注入 + `-p --trust -f`（已支持绝对路径解析，适配 systemd 环境） |
| `cursor-gateway.js` | OpenAI 兼容网关 v2（node 无依赖）：/v1/models、/v1/chat/completions、/healthz、/state |
| `~/.config/systemd/user/cursor-gateway.service` | systemd user unit（ExecStart 指向网关） |
| `.cursor-api-key` | Cursor API key（0600，**不入库**） |

## 启动 / 停止 / 自检

```bash
systemctl --user enable --now cursor-gateway       # 常驻启动（开机自启）
systemctl --user status cursor-gateway             # 状态
systemctl --user restart cursor-gateway            # 重启（改代码后）
systemctl --user stop cursor-gateway               # 停止
curl -s http://127.0.0.1:45200/healthz             # → ok
curl -s http://127.0.0.1:45200/v1/models           # 模型目录
curl -s http://127.0.0.1:45200/state               # 会话映射快照
# 非流式
curl -s -X POST http://127.0.0.1:45200/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"cursor-auto","messages":[{"role":"user","content":"hi"}]}'
# 流式（SSE）
curl -sN -X POST http://127.0.0.1:45200/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"cursor-auto","stream":true,"messages":[{"role":"user","content":"hi"}]}'
```

环境变量：`CURSOR_GATEWAY_PORT` / `CURSOR_GATEWAY_HOST` / `CURSOR_AGENT_SH` /
`CURSOR_GATEWAY_WORKSPACE` / `CURSOR_GATEWAY_STATE_FILE` / `CURSOR_GATEWAY_SESSION_TTL_MS` /
`CURSOR_GATEWAY_SESSION_MAX` / `CURSOR_GATEWAY_DEBUG`。

## DSH 侧配置（~/.dsh/settings.yaml）

```yaml
llm-pi-ai:
  providers:
    cursor:
      displayName: Cursor CLI
      api: openai-completions
      baseURL: http://127.0.0.1:45200/v1
      headers:
        Authorization: Bearer cursor-local
      models:
        - id: cursor-auto
          name: Cursor Auto
          contextWindow: 200000
          maxTokens: 16384
          reasoningEfforts:
            high: 'high'
        # ... 其余 8 个模型（grok-4.6 xhigh/high/medium/low、grok-4.5-high、
        #     composer-2.5、kimi-k3-high、glm-5.2-high）
```

pi-ai 通过 `installSettingsSection` 动态注册 route：改完 settings.yaml 刷新 Web 页面即可，
模型选择器会出现 "Cursor CLI" 组。备份：`~/.dsh/settings.yaml.bak-20260902-113401`。

## 协议要点（对接 cursor-agent stream-json）

- `assistant` 事件有三种形态：**独立分片**（"P"、"ONG"）、**累积分片**（"P"、"PONG"，
  带 timestamp_ms）、**完整文本重发**（最后一条）。网关用**前缀去重**统一处理：
  - `t == acc` 或 `t` 是 `acc` 前缀 → 跳过（重发）
  - `t` 以 `acc` 开头 → 只发增量 `t[len(acc):]`
  - 否则 → 独立分片，直接发
- `thinking` subtype=delta → `reasoning_content` delta
- `result` 事件：`result` 为权威全文，`usage` → prompt/completion/total tokens
- 流式结束：`finish_reason: stop` chunk → `data: [DONE]`
- 修正 delta 仅在 `!result.includes(acc)`（真丢内容）时发出，避免兜底自身造成重复
- 回归测试：长回复（>200 token）流式拼接后相邻重复短语必须为 0（见 `/tmp/dedup-test.out`）

## 已知限制

1. **工具链**：DSH 的工具调用协议不经过 Cursor（cursor-agent 自己执行工具并只回文本）。
   Cursor 模型在 DSH 里做"思考/分析/回答"可用，DSH 的 bash/fs 工具链不会由它执行。
2. **开销**：每个请求 spawn 一个 cursor-agent 进程，首 token 延迟约 5-10s（含 prefill）。
3. **无会话保持**：跨请求不保留会话（可用 `--resume <chatId>` / `--continue` 改进）。
4. **并发**：cursor-agent 单实例语义，网关未做请求队列；并发请求由 DSH 端控制。
5. **格式依赖**：依赖 stream-json 事件结构，cursor-agent 升级后需回归测试（/tmp/stream-test.out）。

## 模型列表更新

`cd /home/cx/dptest && ./cursor-agent.sh models` 列出账户当前可用模型，
同步改 `cursor-gateway.js` 的 `MODELS` 常量与 settings.yaml 的 models 列表。

---

# 模型层桥（cursor-bridge）— 编排器模式（推荐）

CLI 网关（上面）是 **agent 黑盒**：cursor 自己执行工具，DSH 编排被架空。
要"DSH 主会话当编排器"，用 **模型层桥**：Cursor 只当大脑，`tool_calls` 透传给
DSH 执行，结果回传后 Cursor 继续——DSH 的 agent 循环、沙箱、审批链完整生效。

## 架构

```
DSH 编排器 ←tool_calls/结果→ 桥 :45201 (OpenAI 兼容 SSE)
   └─ 桥内部: Connect/gRPC (agent.v1.AgentService/Run, api2.cursor.sh)
   └─ 工具执行权在 DSH（沙箱/审批），Cursor 只推理
```

来源：社区逆向项目 [egoist/cursor-openai-api](https://github.com/egoist/cursor-openai-api)
（npm 0.0.2，Bun 专属，见下方 patch 记录）。

## 部署（已完成，systemd 常驻）

- 安装位置：`~/.local/share/cursor-openai-api/`（npm tarball + node_modules + patches）
- 服务：`cursor-bridge.service`（systemd user，`PORT=45201`，Restart=always）
- 认证：**crsr_ API key 直接换 token**（跳过浏览器 OAuth）：
  `POST https://api2.cursor.sh/auth/exchange_user_api_key`，`Authorization: Bearer <crsr_ key>`，body `{}`
  → 返回 accessToken/refreshToken，写入 `~/.config/cursor-openai-api/credentials.json`
- **token 约 55 分钟过期**：跑 `node ~/.local/share/cursor-openai-api/refresh-credentials.mjs` 重新换
  （或 `systemctl --user restart cursor-bridge` 前先刷新）
- DSH 注册：`llm-pi-ai.providers.cursor-bridge`（14 模型，baseURL `http://127.0.0.1:45201/v1`）

## 验证结果（2026-09-02 实测）

1. `/v1/models` → 23 模型 ✅
2. **tool_calls 透传**：带 tools 请求 → SSE 返回 `delta.tool_calls`（name+arguments）+ `finish_reason:"tool_calls"`，**未执行工具** ✅
3. **结果回传**：tool 消息回传 → 桥 resume → 模型继续 → 最终文本 ✅
4. 注意：桥**总是 SSE 流式返回**（即使 stream=false）；回复含 `<think>` 标签（Cursor 思考格式）
5. **历史 turns 坑（2026-09-02 修）**：Cursor `AgentService/Run` 对「新 conversationId + 已填 turns」返回
   `Connect error internal: Error`。DSH 切到 BRIDGE 会把整段对话打过来，GUI 就显示
   `[Error: Connect error internal: Error]`。桥已把先前 user/assistant 展平进当前 user 文本，
   每次当首轮发；同一步的 tool 结果仍走 live stream resume。改完需 `systemctl --user restart cursor-bridge`。

## Patch 记录（0.0.2 在 node 22 下修复 4 处）

1. `dist/*.js`：无扩展名 import（Bun 允许，node ESM 不认）→ sed 加 `.js`
2. `dist/proxy.js`：`import.meta.dir`（node 22.22 undefined）→ `fileURLToPath(new URL(...))`
3. `dist/cli-auth.js`：`require("node:fs")`（ESM 下 undefined，被 catch 吞 → 误报 Not logged in）→ ESM import
4. `Bun.spawn`/`Bun.serve`/`Bun.sleep` → node `spawn`/`createServer`/`setTimeout`
   （`Bun.serve` 的 fetch handler 适配为 node http：body 收集 → `Request` → handler → Response 流式写回）

## 风险

- **ToS/封号**：逆向 Cursor 服务违反其 ToS；用 crsr_ key 换 token 属于灰色地带，**知情风险**
- 版本早期（0.0.2），作者迭代快；上游升级后需重新打 patch
- token 过期需刷新；桥无内置自动刷新（见上）
- 替代品：[pwnapplehat/Cursor-OpenAI](https://github.com/pwnapplehat/Cursor-OpenAI)
  （声称 80+ 模型/会话/自动启动，更完整；需 GitHub 7890 代理拉取，未验证）

## 故障排查（2026-09-02）

### `[Error: Connect error internal: Error]` / `resource_exhausted`
**性质**：Cursor 服务端**瞬时限流/抖动**（连续请求或高峰期触发；冷却 30-60s 恢复；
glm/kimi 曾报 resource_exhausted = 订阅配额/速率）。不是桥或 DSH 配置问题。
**缓解**：`cursor-bridge` provider 已配 `retryPolicy: {mode: normal, maxRetries: 3, backoff...}`，
DSH 层自动重试；仍失败时等 1 分钟或换模型（grok 系列最稳）。

### 桥 500: `Cannot read properties of undefined (reading 'parameters')`
**根因**：DSH 的 pi-ai 发 tools 用**顶层格式** `{name, description, parameters}`，
桥原代码只认 OpenAI wrapper `{type:"function", function:{...}}` → `t.function` 为 undefined。
**修复**：`buildMcpToolDefinitions` 改为 `const fn = t.function || t;`（兼容两种格式）。
重放 DSH 完整请求（25 工具 + 6KB system）验证通过。
