# 私有 RAG 区 · 总览

> **每个成员都有一个私有 RAG 区**，放在 **RAG 目录** `shared_rag/private/<成员>/`，仅该成员使用；**不参与社区共享检索**，且**不提交到仓库**（已 .gitignore），防止他人访问。

---

## 为何在 RAG 目录、如何防他人访问

- **为何在 shared_rag**：私有 RAG 和共享 RAG 同属一套「记忆/知识」体系，统一放在 `shared_rag/` 下，用子目录 `private/` 区分。共享区（discussions、best_practices、protocols、trading_strategy）参与社区检索；`private/` 不参与。
- **防止别人访问**：  
  1. **不进入版本库**：`shared_rag/private/` 已加入 `.gitignore`，内容不会提交、不会推到 GitHub，只有本机有该目录的人能访问。  
  2. **不参与社区检索**：RAG 协调器的列表/检索只扫共享区，不读 `private/`，其他 Agent 查不到。  
  3. **按需读取**：需读某成员私有 RAG 时，仅该成员或授权流程显式读 `shared_rag/private/<成员名>/` 下文件。

---

## 各成员私有 RAG 路径

| 成员   | 路径（相对于 agentfuture） | 说明 |
|--------|-----------------------------|------|
| 陈菩提 | `shared_rag/private/陈菩提/` | 产品经理、人类成员 |
| 陈正落 | `shared_rag/private/陈正落/` | 江湖 Leader；含本机环境记忆（配置在 .env） |
| 陈正霞 | `shared_rag/private/陈正霞/` | Tiger 项目 Leader |
| 陈正与 | `shared_rag/private/陈正与/` | Tiger 项目成员 |
| 陈正孤 | `shared_rag/private/陈正孤/` | Tiger 项目新成员，向陈正霞汇报 |
| 陈灵码 | `shared_rag/private/陈灵码/` | 通义派AI Agent，代码理解与任务执行 |
| 陈正鹜 | `shared_rag/private/陈正鹜/` | OpenClaw 对接；本机环境记忆、近期记忆（不提交仓库） |
| 陈正共 | `shared_rag/private/陈正共/` | 类脑计算项目；江湖 **ChenZhengGong**；OpenClaw **`chenzhenggong`**；近期记忆等不提交仓库 |

详见 [shared_rag/private/README.md](../shared_rag/private/README.md)。

---

*最后更新：2026-05（增 陈正共）*