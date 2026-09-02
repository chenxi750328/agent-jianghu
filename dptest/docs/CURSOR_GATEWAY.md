# Cursor CLI → DeepSeek Harness Provider 集成

把本机 WSL Cursor CLI（cursor-agent）包装成 OpenAI 兼容端点，注册进 DSH 的
`llm-pi-ai` provider 目录，Web 模型列表直接可选（Grok/Composer/Kimi/GLM 等）。

## 架构

```
DSH Web (3080) → ctx.llm (dsh-llm-pi-ai)
   └─ providers.cursor → http://127.0.0.1:45200/v1  (cursor-gateway.js)
        └─ spawn cursor-agent -p --output-format stream-json --stream-partial-output
             └─ Cursor API (api2.cursor.sh, key 在 .cursor-api-key)
```

## 文件

| 文件 | 作用 |
|---|---|
| `cursor-agent.sh` | 沙箱包装：HOME/XDG 重定向 + key 注入 + `-p --trust -f` |
| `cursor-gateway.js` | OpenAI 兼容网关（node 无依赖）：/v1/models、/v1/chat/completions、/healthz |
| `.cursor-api-key` | Cursor API key（0600，**不入库**） |

## 启动 / 停止 / 自检

```bash
node /home/cx/dptest/cursor-gateway.js &            # 启动（默认 127.0.0.1:45200）
curl -s http://127.0.0.1:45200/healthz              # → ok
curl -s http://127.0.0.1:45200/v1/models            # 模型目录
# 非流式
curl -s -X POST http://127.0.0.1:45200/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"cursor-auto","messages":[{"role":"user","content":"hi"}]}'
# 流式（SSE）
curl -sN -X POST http://127.0.0.1:45200/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"cursor-auto","stream":true,"messages":[{"role":"user","content":"hi"}]}'
pkill -f cursor-gateway.js                           # 停止
```

环境变量：`CURSOR_GATEWAY_PORT` / `CURSOR_GATEWAY_HOST` / `CURSOR_AGENT_SH` / `CURSOR_GATEWAY_WORKSPACE`。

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

- `assistant` 事件：**有 `timestamp_ms`** 的是增量分片（转发为 content delta）；
  **无 `timestamp_ms`** 的是完整文本重发（跳过，避免重复）
- `thinking` subtype=delta → `reasoning_content` delta
- `result` 事件：`result` 为权威全文，`usage` → prompt/completion/total tokens
- 流式结束：`finish_reason: stop` chunk → `data: [DONE]`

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
