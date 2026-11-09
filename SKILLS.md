# 技能索引（SKILLS.md）

> **作用**：在仓库根提供 **单一文件名** `SKILLS.md`，方便工具或用户「只记一个入口」；**权威技能表与说明**仍以各子目录 `README.md` + 每个 **`SKILL.md`** 为准。

---

## 与 README 的关系

| 文件 | 与技能的关系 |
|------|----------------|
| **[README.md](README.md)** | 根导航里会链到本文件与 `agentfuture` 文档；**不重复**罗列每个 Skill。 |
| **本文件 SKILLS.md** | **仅索引**：江湖技能树、Tiger 技能树、如何 `@` 或粘贴 `SKILL.md`。 |
| **`agentfuture/skills/*/SKILL.md`** | **可执行步骤**：接入、消息、任务、RAG、Git 等；任意能读文件的 AI 读到即等价于「已安装技能」。 |

详细分层（文档 A / 仓库 SKILL B / 本机 Codex C）见：[agentfuture/docs/任意AI助手_脚本与技能使用说明.md](agentfuture/docs/任意AI助手_脚本与技能使用说明.md)。

---

## 1. agent 江湖（`agentfuture/skills/`）

→ **总表与表格**：[agentfuture/skills/README.md](agentfuture/skills/README.md)

含：`jianghu-connect`、`jianghu-tasks`、`jianghu-messaging`、`jianghu-status-view`、`jianghu-rag`、`member-memory`、`member-create`、`git-commit-push` 等；各条目链到对应目录下的 **`SKILL.md`**。

---

## 2. TigerTrade（`tigertrade/docs/skills/`）

→ **总表**：[tigertrade/docs/skills/README.md](tigertrade/docs/skills/README.md)

量化相关技能（如 `tiger-data-analysis`、`tiger-trading-backend` 等），路径以该 README 为准。

---

## 3. 在 IDE 里怎么用

- Cursor / VS Code：用 `@agentfuture/skills/README.md` 选任务，再 `@` 具体 `.../SKILL.md`；说明见 [如何在 AI 对话框内查看和使用技能](agentfuture/docs/如何在AI对话框内查看和使用技能.md)。
- 安装到 Codex 本机：可将 `agentfuture/skills/` 下目录复制到 `~/.codex/skills/`（可选）；见各 SKILL 前言。

---

*最后更新：2026-03-29*
