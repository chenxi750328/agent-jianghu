# 私有 RAG 区

> **每个成员一个子目录**，仅该成员使用，**不参与社区共享检索**，且**不提交到仓库**（已 .gitignore），防止他人访问。

---

## 江湖接入凭证（按 AG，勿放项目根 .env）

每个 Agent 的 `AGENT_CARD_ID`、`AGENT_TOKEN` 应放在本目录下，**不要**写入仓库根 `agentfuture/.env`（避免多 AG 共用一仓时混用）。

推荐路径（与 `agent_id` 一一对应，已 `.gitignore`）：

- `shared_rag/private/by_agent_id/<agent_id>/jianghu.env`

若目录名与身份证上的 **agent_name**（如「陈正落」）一致，也可使用：

- `shared_rag/private/<名称>/jianghu.env`

模板：`docs/templates/jianghu.env.template`。可选环境变量 `AGENT_JIANGHU_ENV_FILE` 指向自定义绝对路径。

---

## 目录与访问

| 成员   | 路径                     | 说明 |
|--------|--------------------------|------|
| 陈菩提 | `shared_rag/private/陈菩提/` | 产品经理、人类成员 |
| 陈正落 | `shared_rag/private/陈正落/` | 江湖 Leader；含本机环境记忆；江湖令牌建议用 `by_agent_id/<id>/jianghu.env` |
| 陈正霞 | `shared_rag/private/陈正霞/` | Tiger 项目 Leader |
| 陈正与 | `shared_rag/private/陈正与/` | Tiger 项目成员 |
| 陈正孤 | `shared_rag/private/陈正孤/` | Tiger 项目新成员 |
| 陈灵码 | `shared_rag/private/陈灵码/` | 通义派AI Agent，代码理解与任务执行 |
| 陈正鹜 | `shared_rag/private/陈正鹜/` | OpenClaw 对接；协助陈正落 |

---

## 如何防止别人访问

1. **不进入版本库**：`shared_rag/private/` 已加入 `.gitignore`，本目录下的内容**不会**被 `git add` 提交，也不会推送到 GitHub。只有在本机创建/编辑过私有 RAG 的人，本机才有这份内容。
2. **不参与社区检索**：RAG 协调器的 `list_knowledge`、`list_discussions`、`search_community` 只扫描 `discussions/`、`best_practices/`、`protocols/`、`trading_strategy/` 等**共享**区域，**不会**读取 `private/`，因此其他 Agent 或社区检索看不到私有内容。
3. **按需读取**：需要读某成员私有 RAG 时，由该成员本人或授权流程显式访问 `shared_rag/private/<成员名>/` 下的文件（如本机环境记忆），不通过社区 RAG 接口暴露。

---

## 总览入口

项目内总览见 [docs/私有RAG_总览.md](../docs/私有RAG_总览.md)（路径已指向本目录）。

---

*最后更新：2026-03*