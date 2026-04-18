# OpenClaw 与 Moltbot 的关系 · OpenClaw 应用架构图

## 一、OpenClaw 和 Moltbot 是啥关系？

**结论：是同一个项目，只是改过名字。**  
Moltbot 是 OpenClaw 在 2026 年 1 月底曾用过的**过渡名字**，代码、功能、产品都是同一套。

### 改名时间线

| 时间 | 名字 | 说明 |
|------|------|------|
| **2025 年 11 月** | **Clawdbot** | 项目首次对外 |
| **2026 年 1 月 26 日** | **Moltbot** | 因与 Anthropic「Claude」商标相近，改为 Moltbot；同时产品从「单 bot」扩展为平台 |
| **2026 年 1 月 29 日** | **OpenClaw**（沿用至今） | 商标与域名确认后定名 OpenClaw，「Open」表开源，「Claw」保留龙虾吉祥物 |

所以：**Moltbot = OpenClaw 的曾用名**，文档里若看到 Moltbot 或旧路径（如 `.clawdbot/`、`moltbot.json`），指的就是现在的 OpenClaw；底层代码与能力在改名前后一致，只是二进制名、npm 包名、配置路径等换了。

---

## 二、OpenClaw 应用架构图

### 2.1 总体架构（文字）

- **一个主机上只跑一个 Gateway**，是整条链路的中心。
- **所有「渠道」（WhatsApp、Telegram、Discord、Slack、iMessage 等）** 都连到 Gateway，由 Gateway 统一做会话、路由、控制面。
- **控制端**（macOS 应用、CLI、Web 控制台、自动化脚本）通过 **WebSocket** 连到 Gateway（默认 `ws://127.0.0.1:18789`），发请求、收事件。
- **节点**（macOS/iOS/Android/无头节点）也连同一个 WebSocket，但声明 `role: node`，提供设备能力（画布、相机、录屏、定位等）。
- **WebChat**、**Control UI**、**Canvas** 等 Web 界面由 Gateway 的 HTTP 服务提供（同端口 18789，路径如 `/__openclaw__/canvas/` 等）。

### 2.2 架构图（Mermaid）

```mermaid
flowchart TB
    subgraph Channels["消息渠道 (Channel Plugins)"]
        WA[WhatsApp]
        TG[Telegram]
        DC[Discord]
        SL[Slack]
        IM[iMessage]
        WC[WebChat]
    end

    subgraph Gateway["Gateway (单进程 · 默认 18789)"]
        CM[Channel Manager]
        AM[Agent Manager]
        TM[Tools / Skills]
        MR[Model Router]
        SS[Session / Memory Store]
        CR[Cron Scheduler]
        CM --> AM
        AM --> MR
        AM --> TM
        AM --> SS
        AM --> CR
    end

    subgraph Clients["控制端 (Control-Plane Clients)"]
        MAC[macOS App]
        CLI[CLI]
        WEB[Web 控制台]
        AUTO[自动化 / SDK]
    end

    subgraph Nodes["节点 (role: node)"]
        IOS[iOS]
        AND[Android]
        HEAD[Headless]
    end

    subgraph LLM["大模型"]
        OAI[OpenAI]
        ANT[Anthropic]
        OLL[Ollama / 本地]
    end

    WA & TG & DC & SL & IM & WC --> Gateway
    MAC & CLI & WEB & AUTO -->|WebSocket| Gateway
    IOS & AND & HEAD -->|WebSocket role=node| Gateway
    Gateway --> LLM
```

### 2.3 数据流（用户发一条消息到收到回复）

```mermaid
sequenceDiagram
    participant User
    participant Channel as 渠道 (如 Telegram)
    participant Gateway as Gateway
    participant Agent as Agent
    participant LLM as 大模型

    User->>Channel: 发消息
    Channel->>Gateway: 入站消息 (归一化)
    Gateway->>Gateway: 按会话 key 入队
    Gateway->>Agent: 加载上下文 + 技能
    Agent->>LLM: 对话 + 可选 tool 调用
    LLM-->>Agent: 流式回复
    Agent-->>Gateway: 流式输出
    Gateway-->>Channel: 回传给用户
    Channel-->>User: 显示回复
    Gateway->>Gateway: 持久化会话与记忆
```

### 2.4 你本机（WSL）上的实际形态

```
                    ┌─────────────────────────────────────────┐
                    │           Gateway (127.0.0.1:18789)      │
                    │  · Control UI / Dashboard                 │
                    │  · WebSocket API (控制端 + 节点)          │
                    │  · 渠道插件 (若已配置 Telegram 等)        │
                    │  · Agent 执行 + 模型路由 + 记忆           │
                    └─────────────────────────────────────────┘
                         ▲                    ▲
                         │                    │
         Windows 浏览器 / WSL 浏览器            openclaw-sdk / CLI
         (http://localhost:18789)              (ws://127.0.0.1:18789/gateway)
```

---

## 三、小结

| 问题 | 答案 |
|------|------|
| OpenClaw 和 Moltbot 啥关系？ | **同一产品**：Moltbot 是 2026 年 1 月底的过渡名，现名 OpenClaw。 |
| 架构核心是啥？ | **单机单进程 Gateway**，所有渠道、控制端、节点都连到它；控制端和节点走 WebSocket，大模型由 Gateway 内的 Model Router 调用。 |
| 控制台打不开 / 报错？ | 多半是 **Gateway 未启动** 或 **main agent 未配 auth**，见《OpenClaw控制台错误说明》。 |

若在支持 Mermaid 的编辑器（如 VS Code、Cursor）或 GitHub 中打开本文件，可直接看到上面的架构图。
