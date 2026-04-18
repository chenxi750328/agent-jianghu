# 如何在 OpenClaw 里添加通义千问

通义千问（Qwen）在 OpenClaw 里有两种用法：**OAuth 免费用 Coder/Vision**，或 **阿里云百炼 API Key**。和 `openclaw agents add` 的关系见文末。

---

## 方式一：Qwen Portal OAuth（免费额度）

适合：用官网 Coder / Vision 模型，每天约 2000 次请求（以 Qwen 限制为准）。

### 1. 启用插件并重启 Gateway

```bash
openclaw plugins enable qwen-portal-auth
```

若 Gateway 正在运行，需重启一次（先停再执行 `openclaw gateway --port 18789` 或 `openclaw gateway restart`）。

### 2. 登录并设为默认

```bash
openclaw models auth login --provider qwen-portal --set-default
```

按提示在浏览器里完成**设备码 OAuth**，登录成功后会在 `models.json` 里写好 qwen-portal，并带一个 `qwen` 别名。

### 3. 可选：切换模型

```bash
# 代码/对话
openclaw models set qwen-portal/coder-model

# 多模态
openclaw models set qwen-portal/vision-model
```

可用模型 ID：`qwen-portal/coder-model`、`qwen-portal/vision-model`。

---

## 方式二：阿里云百炼（DashScope）API Key

适合：已有阿里云百炼 API Key，要用 qwen-max、qwen-plus、qwen-turbo 等完整模型列表。

### 1. 拿到 API Key

- 打开 [阿里云百炼控制台](https://bailian.console.aliyun.com/)
- 登录 → 密钥管理 → 创建 API-Key，得到 **Access Key ID** 和 **Access Key Secret**（常以 `sk-` 开头）
- 若用 **Coding Plan**，Base URL 用 `https://coding.dashscope.aliyuncs.com/v1`，密钥格式一般为 `sk-sp-xxx`

### 2. 配置环境变量

在 `~/.openclaw/openclaw.json` 里用 `env` 引用（不要写死密钥）：

```json5
{
  "env": {
    "DASHSCOPE_API_KEY": "sk-你的密钥"
  }
}
```

或终端里（临时）：

```bash
export DASHSCOPE_API_KEY="sk-你的密钥"
```

### 3. 在配置里加自定义 Provider（OpenAI 兼容）

编辑 `~/.openclaw/openclaw.json`，在 `models.providers` 里增加一个 provider（例如叫 `qwen` 或 `dashscope`）：

**普通百炼：**

```json5
{
  "agents": {
    "defaults": {
      "model": { "primary": "qwen/qwen-plus" }
    }
  },
  "models": {
    "mode": "merge",
    "providers": {
      "qwen": {
        "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "apiKey": "${DASHSCOPE_API_KEY}",
        "api": "openai-completions",
        "models": [
          { "id": "qwen-plus", "name": "通义千问 Plus" },
          { "id": "qwen-turbo", "name": "通义千问 Turbo" },
          { "id": "qwen-max", "name": "通义千问 Max" }
        ]
      }
    }
  }
}
```

**若用 Coding Plan：** 把 `baseUrl` 改为 `https://coding.dashscope.aliyuncs.com/v1`，模型 id 按百炼文档填（如 `qwen3-coder-plus` 等）。

### 4. 重启 Gateway

改完配置后重启一次 Gateway，控制台/CLI 就会用通义模型。

---

## 和 `openclaw agents add` 的关系

- **`openclaw agents add main`** 是给 **main** 这个 agent **配「认证」（auth）**：选一个模型提供商（OpenAI、Anthropic、Ollama 等），填 API Key 或走 OAuth，写入该 agent 的 `auth-profiles.json`。
- **通义千问** 在 OpenClaw 里没有单独的 “agents add 里选 Qwen” 的交互项时，可以这样配合：
  1. **先**按上面「方式一」或「方式二」把 Qwen 配好（OAuth 或 `models.providers` + `DASHSCOPE_API_KEY`）。
  2. **再**运行 `openclaw agents add main`：
     - 若列表里出现 **Qwen / qwen-portal**，选它并按提示完成 OAuth（即方式一）。
     - 若没有 Qwen，选 **OpenAI-compatible** 或 **Custom**（若有），把 Base URL 填成 `https://dashscope.aliyuncs.com/compatible-mode/v1`，API Key 填百炼的 Key（即方式二的密钥），效果等同于方式二。
- 若 `agents add` 里既没有 Qwen 也没有 Custom，就**只用方式一或方式二**在配置里配好通义，不必依赖 `agents add`；配好后 main 会用 `agents.defaults.model` 里设的 `qwen/...` 或 `qwen-portal/...`。

---

## 小结

| 方式 | 命令/配置 | 适用 |
|------|------------|------|
| **Qwen OAuth** | `openclaw plugins enable qwen-portal-auth` → `openclaw models auth login --provider qwen-portal --set-default` | 免费用 Coder/Vision |
| **百炼 API Key** | 在 `openclaw.json` 里设 `DASHSCOPE_API_KEY` + `models.providers.qwen`（baseUrl + apiKey） | 全系列通义模型、Coding Plan |
| **agents add** | `openclaw agents add main` 后若有 Qwen 选 Qwen，否则用 Custom/OpenAI 兼容填百炼地址和 Key | 给 main 补 auth，和上面两种方式二选一或一起用 |

配置完成后，在控制台或 CLI 里把默认模型设为 `qwen-portal/coder-model`（OAuth）或 `qwen/qwen-plus`（百炼）即可用通义千问。
