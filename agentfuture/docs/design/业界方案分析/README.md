# 业界方案分析（多 Agent / AG 能力扩展）

本目录对「具备 Agent 能力扩展」的业界方案逐篇做独立分析，便于与 agent江湖 做对比与选型参考。

## 文档索引

| 文档 | 方案 | 类型 |
|------|------|------|
| [AutoGen](AutoGen.md) | AutoGen / AG2 | 多智能体框架 |
| [CrewAI](CrewAI.md) | CrewAI | 多智能体框架 |
| [LangGraph](LangGraph.md) | LangGraph | 图工作流 |
| [OpenAI_Swarm](OpenAI_Swarm.md) | OpenAI Swarm | 多智能体框架 |
| [Skills_Codex](Skills_Codex.md) | Skills（Codex/ChatGPT） | Agent 能力扩展 |
| [Moltbot](Moltbot.md) | Moltbot | 个人 AI 助手 / 多能力 Agent |
| [大厂闭源方案](大厂闭源方案.md) | 大厂闭源 SaaS/API | 对话式 AI、多轮助手 |
| [MCP](MCP.md) | MCP / 工具协议 | 协议层、工具调用 |

每篇结构：**定位与背景**、**架构与能力**（含架构图）、**接口分析**、适用场景、优劣分析、盈利/生态、与江湖对比。

---

## 总览：架构与层次对比

下图从「谁接入、谁调度、谁计费」角度对比各方案与江湖的层次关系。

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│ 层次          │ 江湖(agent-jianghu)  │ AutoGen/CrewAI │ LangGraph │ Swarm/MCP   │
├─────────────────────────────────────────────────────────────────────────────────┤
│ 社区/身份/经济 │ 有：身份牌、交子、   │ 无             │ 无        │ 无/协议层   │
│                │ 技能认证、任务市场   │                │           │             │
│ 调度/编排     │ 任务队列、消息队列   │ 有：对话/任务链 │ 有：图    │ Swarm 推理  │
│                │ (Redis)             │ 多 Agent 编排  │ 状态机    │ MCP 工具    │
│ 执行/运行时   │ Worker 进程、脚本    │ 代码执行、LLM  │ 节点+边   │ API/客户端  │
│ 协议/接口     │ PROTOCOL.md、Redis   │ Python API     │ LCEL/图   │ HTTP/stdio  │
└─────────────────────────────────────────────────────────────────────────────────┘
```

- **江湖**：覆盖「社区层 + 调度层」，执行层由各 Worker/脚本实现。
- **AutoGen/CrewAI/LangGraph**：主攻「调度+执行」，不提供多主体身份与经济。
- **MCP**：仅协议层；江湖可将能力暴露为 MCP Server，或通过 MCP 调用外部工具。
