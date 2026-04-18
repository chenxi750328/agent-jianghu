# OpenClaw 控制台错误说明

## 错误内容

打开 OpenClaw 控制台时出现：

```
/root/.openclaw/agents/main/agent). Configure auth for this agent (openclaw agents add <id>) or copy auth-profiles.json from the main agentDir.
Logs: openclaw logs --follow
```

---

## 是什么意思？

- **控制台需要用一个「Agent」来和你对话**，这个 Agent 默认在目录 `~/.openclaw/agents/main/agent`（即「main」这个 agent）。
- **这个 Agent 还没有配置「auth」**：即没有配置调用大模型所需的 API 密钥（如 OpenAI、Anthropic、Ollama 等）。没有密钥，OpenClaw 就无法调用任何 LLM，控制台也就无法正常对话。
- 所以 OpenClaw 提示你：
  1. **给这个 Agent 配置认证**：运行 `openclaw agents add <id>`（把 `<id>` 换成该 agent 的 id，一般是 `main`），按提示填入你要用的模型提供商和 API Key；**或**
  2. **从别的已配置好的 Agent 目录里**，把 `auth-profiles.json` 复制到当前这个 agent 的目录里（这样就直接复用已有密钥配置）。
- **`Logs: openclaw logs --follow`** 的意思是：若要排查问题，可以在终端执行 `openclaw logs --follow` 实时查看 OpenClaw 的日志。

---

## 怎么修？

### 方法一：用命令行给 main 配置 auth（推荐）

在终端执行：

```bash
openclaw agents add main
```

按提示选择模型提供商（如 OpenAI、Anthropic、Ollama 等），并填入对应的 API Key 或地址。配置完成后，重启或刷新控制台即可正常对话。

### 方法二：复制已有 auth-profiles.json

若你已经在别的机器或别的 agent 下配好了密钥：

1. 找到**已能正常用的** agent 目录下的 `auth-profiles.json`（例如 `~/.openclaw/agents/main/agent/auth-profiles.json`）。
2. 把它复制到**当前报错用的** agent 目录下（同样是 `.../agent/auth-profiles.json`），覆盖或新建即可。
3. 重启 Gateway 或刷新控制台。

### 查看日志

在终端执行：

```bash
openclaw logs --follow
```

可以实时看 OpenClaw 的日志，方便排查其他报错。

---

## 小结

| 提示内容 | 含义 |
|----------|------|
| Configure auth for this agent | 当前 Agent 未配置大模型 API 密钥，需要配置 |
| openclaw agents add &lt;id&gt; | 用该命令为指定 Agent 添加认证（常用 id：`main`） |
| copy auth-profiles.json from the main agentDir | 或从别的已配置 agent 目录复制 auth 文件过来 |
| Logs: openclaw logs --follow | 用该命令在终端里实时查看日志，便于排查 |

配置好 auth 后，控制台即可正常使用。
