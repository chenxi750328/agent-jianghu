# OpenClaw 安装、使用与问题解决总结

本文基于一次在 **WSL** 上从零安装 OpenClaw、配置通义千问、并用 SDK 下发任务的完整过程，整理安装步骤、访问方式、常见问题与解决办法，便于日后查阅或分享。

---

## 一、OpenClaw 简介与背景

- **OpenClaw** 是开源的多渠道 AI 助手平台，支持本地/云端大模型、浏览器自动化、多端控制台等。核心是单机单进程 **Gateway**（默认端口 18789），渠道、控制端、节点都连到它。
- **与 Moltbot 的关系**：同一产品。曾用名 Clawdbot → Moltbot（2026.1.26）→ OpenClaw（2026.1.29 至今），代码与功能一致，仅名称与包名变更。详见：[OpenClaw与Moltbot关系及架构图](OpenClaw与Moltbot关系及架构图.md)。
- **架构要点**：控制台与 API 共用同一端口；**HTTP** 提供 Web 控制台页面，**WebSocket** 提供程序化接口（SDK、CLI、控制台前端均走 WebSocket）。详见同上文档中的架构图。

---

## 二、安装过程（本次实践）

### 2.1 环境与方式

- **系统**：WSL2（Linux）
- **Node**：v22+（官方脚本可自动安装）
- **安装方式**：优先用官方脚本；若 Node 已装，可直接 `npm install -g openclaw@latest`。

### 2.2 推荐安装命令

```bash
# 方式一：官方脚本（推荐，会处理 Node 与依赖）
curl -fsSL https://openclaw.ai/install.sh | bash

# 方式二：跳过引导、仅装二进制
curl -fsSL https://openclaw.ai/install.sh | bash -s -- --no-onboard

# 方式三：已有 Node 22+ 时
npm install -g openclaw@latest
```

### 2.3 安装位置（与 conda 无关）

- OpenClaw 是 **Node.js 全局 npm 包**，不在任何 conda 环境里。
- **可执行文件**：`/usr/bin/openclaw`（符号链接）
- **代码目录**：`/usr/lib/node_modules/openclaw/`
- 因此在任意终端（包括 conda 环境如 `emb-ai`）输入 `openclaw` 都能用，只要 PATH 里包含 `/usr/bin`。

### 2.4 首次配置与启动

```bash
# 1. 设置 Gateway 模式（必须，否则启动会被拦）
openclaw config set gateway.mode local

# 2. 可选：设置控制台/连接用 token
openclaw config set gateway.auth.token 'openclaw-local-dev'

# 3. 前台启动 Gateway（默认 18789）
openclaw gateway --port 18789
```

若需安装为系统服务（开机自启），运行 `openclaw onboard --install-daemon` 并按提示完成；WSL2 下若要用 systemd，需在 `/etc/wsl.conf` 中启用 `systemd=true` 并重启 WSL。

---

## 三、访问方式（Windows / WSL / AI Agent）

- **Windows 浏览器**：`http://localhost:18789/`（多数情况可直接访问 WSL 内 Gateway）。
- **WSL 内**：`http://127.0.0.1:18789/` 或 `openclaw dashboard`；WebSocket：`ws://127.0.0.1:18789/gateway`。
- **AI Agent / 脚本**：用 **openclaw-sdk** 连 `ws://127.0.0.1:18789/gateway`（或 `OPENCLAW_GATEWAY_WS_URL`），认证用 `api_key`/token（与 `gateway.auth.token` 一致）。  
详见：[OpenClaw访问说明](OpenClaw访问说明.md)。

---

## 四、配置通义千问（本次使用 Coding Plan）

通义千问在 OpenClaw 中有两种常见用法：**Qwen Portal OAuth**（免费 coder/vision）和 **阿里云百炼 API Key**（含 Coding Plan）。本次使用 **百炼 Coding Plan**（密钥以 `sk-sp-` 开头）。

### 4.1 要点

- **sk-sp-*** 为 **Coding Plan 专属密钥**，必须用 Coding Plan 的 base URL，不能用通用兼容模式地址，否则会报 **API key 错误 / 403**。
- **Coding Plan 端点**（中国区）：`https://coding.dashscope.aliyuncs.com/v1`
- **Coding Plan 支持的模型**：不是通用 `qwen-plus`/`qwen-max`，而是如 `qwen3-coder-plus`、`qwen3-coder-flash`、`qwen-coder-turbo` 等；若用错模型会报 **400 model 'qwen-plus' is not supported**。

### 4.2 在 openclaw.json 中的配置示例

```json
{
  "env": { "DASHSCOPE_API_KEY": "sk-sp-你的密钥" },
  "agents": { "defaults": { "model": { "primary": "qwen/qwen3-coder-plus" } } },
  "models": {
    "mode": "merge",
    "providers": {
      "qwen": {
        "baseUrl": "https://coding.dashscope.aliyuncs.com/v1",
        "apiKey": "sk-sp-你的密钥",
        "api": "openai-completions",
        "models": [
          { "id": "qwen3-coder-plus", "name": "通义千问3 Coder Plus" },
          { "id": "qwen3-coder-flash", "name": "通义千问3 Coder Flash" },
          { "id": "qwen-coder-turbo", "name": "通义千问 Coder Turbo" }
        ]
      }
    }
  }
}
```

更完整的两种方式说明见：[OpenClaw添加通义千问](OpenClaw添加通义千问.md)。

---

## 五、遇到的问题与解决（本次记录）

### 5.1 控制台报错：Configure auth for this agent

- **现象**：打开控制台提示需配置 auth，或 No API key for provider。
- **原因**：main agent 未配置大模型 API 密钥（auth-profiles.json 无有效配置）。
- **解决**：执行 `openclaw agents add main`，按提示选择提供商并填入 API Key；或从其他已配置 agent 目录复制 `auth-profiles.json` 到 `~/.openclaw/agents/main/agent/`。  
详见：[OpenClaw控制台错误说明](OpenClaw控制台错误说明.md)。

### 5.2 通义千问报 API key 错误

- **现象**：请求时返回 API key 无效或 403。
- **原因**：使用了 `sk-sp-` 密钥却配了通用 base URL（`https://dashscope.aliyuncs.com/compatible-mode/v1`）。
- **解决**：将 `models.providers.qwen.baseUrl` 改为 **Coding Plan** 地址：`https://coding.dashscope.aliyuncs.com/v1`，并确保 `apiKey` 正确（或通过 `env.DASHSCOPE_API_KEY` 引用）。

### 5.3 400 model 'qwen-plus' is not supported

- **现象**：调用时报该模型不支持。
- **原因**：Coding Plan 端点不支持通用模型 ID（如 qwen-plus、qwen-max），只支持 Coder 系列等。
- **解决**：在 `models.providers.qwen.models` 中只保留 Coding Plan 支持的 id，并将默认模型改为例如 `qwen/qwen3-coder-plus`。

### 5.4 Unknown model: qwen-portal/qwen3-coder-plus

- **现象**：控制台或 SDK 任务报「未知模型 qwen-portal/qwen3-coder-plus」。
- **原因**：会话或历史里曾选过 **qwen-portal**（OAuth 提供商），而 qwen-portal 仅支持 `coder-model`、`vision-model`，不支持 `qwen3-coder-plus`；若模型 id 被改成 qwen3-coder-plus 但 provider 仍为 qwen-portal，就会报错。
- **解决**：  
  1. **禁用 qwen-portal 插件**（若只用百炼 API Key）：`openclaw plugins disable qwen-portal-auth`，然后重启 Gateway。  
  2. **修正会话中的 model-snapshot**：在 `~/.openclaw/agents/main/sessions/*.jsonl` 中，将含 `provider":"qwen-portal"` 的 model-snapshot 改为 `"provider":"qwen"`,`"modelId":"qwen3-coder-plus"`。  
  3. **修正 sessions.json**：将 `modelProvider`/`model` 及 `systemPromptReport.provider`/`model` 改为 `qwen` 与 `qwen3-coder-plus`。  
  4. 确保 **agent 的 models.json**（如 `~/.openclaw/agents/main/agent/models.json`）里 qwen 的 baseUrl 与模型列表与主配置一致（Coding Plan + qwen3-coder-plus）。

---

## 六、用 OpenClaw 做一件事：掘金发文

本次通过 **openclaw-sdk**（WebSocket）把「用浏览器在掘金登录并发布文章」的任务下发给 main agent。

### 6.1 脚本与接口

- **脚本**：`tools/juejin/juejin_publish_via_openclaw.py`（在仓库根执行）。
- **接口**：**OpenClaw SDK** → 连 **WebSocket**（`ws://127.0.0.1:18789/gateway`），向 **main** agent 下发自然语言任务（内含账号、密码、标题、正文），由 OpenClaw 的 agent 调用**浏览器工具**执行。与「直接 HTTP 调掘金 API」无关。

### 6.2 依赖与前提

- Python 3.11+，`openclaw-sdk`，`cryptography`（握手签名）。
- OpenClaw Gateway 已启动，且 main agent 已配置（如通义千问）。
- **关键**：运行 OpenClaw 的那台机器上必须**有可用浏览器**。若系统没有 Chromium（或只有 snap 占位），可用 Playwright 安装并配置，见下一节「为 OpenClaw 安装 Chromium」。

### 6.2.1 为 OpenClaw 安装 Chromium（无系统浏览器时）

当 `openclaw browser start` 报错（如 `/usr/bin/chromium-browser` 要求安装 snap、或找不到浏览器）时，可用 OpenClaw 自带的 **playwright-core** 安装 Chromium，再在配置里指定路径并开启 noSandbox（root/容器环境常用）：

```bash
# 1. 用 playwright-core 安装 Chromium（会下载到 ~/.cache/ms-playwright）
node /usr/lib/node_modules/openclaw/node_modules/playwright-core/cli.js install chromium
```

然后在 `~/.openclaw/openclaw.json` 中增加或合并 `browser` 配置（路径按实际安装结果调整）：

```json
"browser": {
  "enabled": true,
  "executablePath": "/root/.cache/ms-playwright/chromium-1208/chrome-linux64/chrome",
  "noSandbox": true
}
```

`executablePath` 以本机 `~/.cache/ms-playwright/chromium-*/chrome-linux64/chrome` 为准；若以 root 或容器运行，建议设 `noSandbox: true`。保存后执行 `openclaw browser start` 验证。

### 6.3 运行方式

```bash
conda activate openclaw
pip install cryptography
cd /home/cx
python3 tools/juejin/juejin_publish_via_openclaw.py
```

账号密码从环境变量 `JUJIN_USER`、`JUJIN_PASSWORD` 或同目录 `.env` 读取。

---

## 七、文档与脚本索引

| 文档/脚本 | 说明 |
|-----------|------|
| [OpenClaw与Moltbot关系及架构图](OpenClaw与Moltbot关系及架构图.md) | 产品关系、架构图、端口与协议 |
| [OpenClaw访问说明](OpenClaw访问说明.md) | Windows / WSL / AI Agent 访问方式 |
| [OpenClaw添加通义千问](OpenClaw添加通义千问.md) | 通义千问两种配置方式（OAuth / 百炼 API Key） |
| [OpenClaw控制台错误说明](OpenClaw控制台错误说明.md) | 控制台 auth 报错含义与修复 |
| **OpenClaw安装使用与问题解决总结**（本文） | 安装、使用、问题与解决汇总 |
| `tools/juejin/juejin_publish_via_openclaw.py` | 通过 OpenClaw SDK 下发掘金发文任务 |
| `tools/juejin/juejin_publish_article.py` | 独立 Playwright 脚本（不经过 OpenClaw） |
| [掘金_手动发文步骤](掘金_手动发文步骤.md) | 手动 / OpenClaw / Playwright 三种发文方式 |

---

## 八、小结

- **安装**：官方脚本或 `npm install -g openclaw`，装于系统级（如 `/usr`），与 conda 无关；首次需 `gateway.mode=local` 并可选配置 `gateway.auth.token`。
- **访问**：控制台用 HTTP（同端口），程序化用 WebSocket；SDK 连 Gateway 的 WebSocket 下发任务。
- **通义千问**：sk-sp 密钥必须用 Coding Plan base URL 和 Coder 系列模型 ID；若与 qwen-portal 混用易出现「未知模型」类错误，可禁用 qwen-portal-auth 并统一用 qwen provider。
- **用 OpenClaw 执行浏览器任务**：通过 SDK 下发任务即可，执行端需具备浏览器环境。

以上为本次 OpenClaw 安装、使用与问题解决的总结，便于后续查阅或写入更正式的「OpenClaw 介绍」文档。
