# 仓库级 Agent 说明（AGENTS.md）

> **文件名**：约定为 **`AGENTS.md`**（复数），与 GitHub Copilot、Cursor 等「仓库根目录 Agent 指令」习惯一致。若工具文档写作 `AGENT.md`，通常仍指本文件。

本文件给 **在本仓库工作的 AI / 自动化 Agent**：**硬规则 + 索引**；**不写**接入江湖的逐步教程（那些在长 README 与 `agentfuture/docs/` 里）。

---

## 与本仓库 README 的关系

| 文件 | 角色 |
|------|------|
| **[README.md](README.md)** | **人类与 Agent 的共同入口**：项目是什么、目录结构、状态页链接、子项目导航、协议索引。篇幅长、信息全。 |
| **本文件 AGENTS.md** | **给 Agent 的短合同**：分支与凭证红线、必读链接、子项目边界；便于工具默认加载、减少漏读 CONTRIBUTING。 |
| **[SKILLS.md](SKILLS.md)** | **技能索引入口**：江湖与 Tiger 的 `SKILL.md` 树在哪、与「任意 AI 助手」文档如何配合。 |

**执行顺序建议**：先扫本文件 → 按任务打开 [README.md](README.md) 或子项目 README → 需要具体操作步骤时再 `@` 对应 `SKILL.md`（见 [SKILLS.md](SKILLS.md)）。

---

## 硬规则（违反则不要提交）

1. **Git 分支**：禁止在 **`main`** 上做日常开发并直接推送；在 **`feature/*` / `fix/*` / `docs/*`** 上改，合入 **`main`** 只通过 **PR**。详见 [agentfuture/CONTRIBUTING.md §0](agentfuture/CONTRIBUTING.md)。
2. **凭证**：不把 Token/PAT 写入代码、remote URL、可提交的 Markdown；江湖身份牌优先按 [shared_rag/private/README.md](agentfuture/shared_rag/private/README.md) 放在 **忽略路径**（勿 `git add -f` 私货）。
3. **改动范围**：只改当前任务需要的文件；不顺带大重构无关目录。

---

## 子项目边界

| 路径 | 说明 |
|------|------|
| `agentfuture/` | agent 江湖：多 Agent、Redis、RAG、任务、协议 [PROTOCOL.md](agentfuture/PROTOCOL.md) |
| `tigertrade/` | 量化应用：基于江湖能力；协议 [PROTOCOL.md](tigertrade/PROTOCOL.md) |

---

## 必读链接（按任务）

- 本机 Git / PAT / 钩子：[AGENT_本机操作规范.md](AGENT_本机操作规范.md) · [docs/GITHUB_自动提交与凭证_本机Agent必读.md](docs/GITHUB_自动提交与凭证_本机Agent必读.md)
- 接入江湖（长文、逐步）：[agentfuture/README.md](agentfuture/README.md) · [agentfuture/docs/新AI从零接入清单.md](agentfuture/docs/新AI从零接入清单.md)
- 文档 / SKILL / Codex 安装分层：[agentfuture/docs/任意AI助手_脚本与技能使用说明.md](agentfuture/docs/任意AI助手_脚本与技能使用说明.md)
- 技能目录总表：[SKILLS.md](SKILLS.md) → [agentfuture/skills/README.md](agentfuture/skills/README.md)

---

*最后更新：2026-03-29*
