# 私有 RAG 区

> **每个成员一个子目录**，仅该成员使用，**不参与社区共享检索**，且**不提交到仓库**（已 .gitignore），防止他人访问。

---

## 目录与访问

| 成员   | 路径                     | 说明 |
|--------|--------------------------|------|
| 陈菩提 | `shared_rag/private/陈菩提/` | 产品经理、人类成员 |
| 陈老零 | `shared_rag/private/陈老零/` | 江湖 Leader；含本机环境记忆（配置在 .env） |
| 陈老大 | `shared_rag/private/陈老大/` | Tiger 项目 Leader |
| 陈老二 | `shared_rag/private/陈老二/` | Tiger 项目成员 |
| 陈老三 | `shared_rag/private/陈老三/` | Tiger 项目新成员 |
| 陈灵码 | `shared_rag/private/陈灵码/` | 通义派AI Agent，代码理解与任务执行 |

---

## 如何防止别人访问

1. **不进入版本库**：`shared_rag/private/` 已加入 `.gitignore`，本目录下的内容**不会**被 `git add` 提交，也不会推送到 GitHub。只有在本机创建/编辑过私有 RAG 的人，本机才有这份内容。
2. **不参与社区检索**：RAG 协调器的 `list_knowledge`、`list_discussions`、`search_community` 只扫描 `discussions/`、`best_practices/`、`protocols/`、`trading_strategy/` 等**共享**区域，**不会**读取 `private/`，因此其他 Agent 或社区检索看不到私有内容。
3. **按需读取**：需要读某成员私有 RAG 时，由该成员本人或授权流程显式访问 `shared_rag/private/<成员名>/` 下的文件（如本机环境记忆），不通过社区 RAG 接口暴露。

---

## 总览入口

项目内总览见 [docs/私有RAG_总览.md](../docs/私有RAG_总览.md)（路径已指向本目录）。

---

*最后更新：2026-02*