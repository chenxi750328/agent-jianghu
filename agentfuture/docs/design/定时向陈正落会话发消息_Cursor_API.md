# 定时给陈正落会话发消息（Cursor API 方案）

> 问题：如何**定时**给「陈正落」这个 AI 会话发一条消息，让陈正落「醒来干活」？  
> 结论：陈正霞说的「AI 对话框可以接受消息」在当前设计里是**收件箱**（AI 每次请求时去读）；真要「往会话里塞一条消息」可以用 **Cursor Background Agent API** 的 followup 接口。

---

## 一、陈正霞说的「AI 对话框可以接受 MCP 消息」指什么？

当前设计（见 [常驻进程为耳朵与MCP收件箱桥接](常驻进程为耳朵与MCP收件箱桥接.md)）是：

| 方式 | 含义 | 谁触发 AI 跑起来？ |
|------|------|-------------------|
| **收件箱（文件）** | 常驻进程收到消息后写入 `shared_rag/private/陈正霞/收件箱.md`；规则约定：身份为陈正霞时**每次请求开始先读该文件**。 | **还是用户**：用户发一条消息 → AI 被唤起 → 先读收件箱再回复。收件箱只是「喂给 AI 的上下文」，不是「往对话里新加一条用户消息」。 |
| **收件箱（MCP 工具）** | 江湖 MCP Server 提供 `jianghu_get_inbox(agent_id)`，AI 在会话里**主动调用**该工具取收件箱内容。 | 同样：**用户先发消息**，AI 才会跑、才会去调 MCP。 |

**MCP 官方的 notifications**（见 [MCP Architecture](https://modelcontextprotocol.io/docs/learn/architecture#notifications)）是「**工具列表变更**」等——Server 通知 Client「我这边工具变了，请刷新」，**不是**「给聊天窗口塞一条用户消息」。所以：**单靠 MCP，不能实现「定时往某个会话框发一条消息」**。

---

## 二、怎么定时给某个会话框发消息？

**Cursor 提供 Background Agent API**，其中有一个接口可以**向已存在的 agent 会话追加一条指令**：

| 项目 | 说明 |
|------|------|
| **接口** | `POST https://api.cursor.com/v0/agents/{id}/followup` |
| **作用** | 向指定 `id` 的 **Background Agent** 发送一条 followup（相当于在该会话里多一条「用户指令」），会触发该 agent 执行。 |
| **请求** | `Authorization: Bearer <token>`，Body: `{"prompt": {"text": "陈正落，闹钟响了，该干活了。请按检查清单执行当日例行。"}}` |
| **文档** | [Cursor Docs - Add Followup](https://docs.cursor.com/en/background-agent/api/add-followup) |

因此：**只要有一个「陈正落」对应的 agent id，再用 cron 每 30 分钟调一次该接口**，就能实现「定时给陈正落会话发一条消息，让他醒来干活」。

---

## 三、需要什么

1. **Cursor API Token**  
   需在 Cursor 账号/团队里拿到可调 Background Agent API 的 Bearer token（具体见 Cursor 文档或 Dashboard）。

2. **陈正落的 Agent ID**  
   - 若使用 **Background Agent**：通过 [Launch an Agent](https://docs.cursor.com/en/background-agent/api/launch-an-agent) 启动一个 agent（可带规则/上下文指定其为陈正落），返回的 `id` 即 agent id；之后定时向该 id 发 followup。  
   - 若 Cursor 支持「把当前某个聊天会话绑定为 agent 并返回 id」：则用该 id 即可；需查 Cursor 文档是否支持「已有会话 → agent id」的映射。

3. **定时触发**  
   本机 cron 或任意调度每 30 分钟执行一次，例如：
   ```bash
   curl -X POST "https://api.cursor.com/v0/agents/${CURSOR_AGENT_ID}/followup" \
     -H "Authorization: Bearer ${CURSOR_API_TOKEN}" \
     -H "Content-Type: application/json" \
     -d '{"prompt":{"text":"陈正落，闹钟响了，该干活了。请先读 每日例行_检查清单 与 主动任务识别与执行，执行当日例行。"}}'
   ```

---

## 四、与本仓库的衔接

- **提醒文件方案**（已做）：cron 每 30 分钟写 `shared_rag/private/陈正落/提醒_该干活了.txt`，陈正落**下次进会话时**先读该文件再执行例行。不依赖 Cursor API，但**不会主动唤起**会话。  
- **Cursor API 方案**（本文）：定时向陈正落的 agent 发 followup，**会真正触发一次 AI 运行**（只要该 agent 存在且 Cursor 在跑），相当于「定时给会话发消息」。

两者可并存：有 Cursor API 时用 followup 定时发消息；没有时退化为提醒文件，下次进会话再处理。

---

*最后更新：2026-02*
