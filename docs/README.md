# 协议文档

> AgentFuture多Agent协作系统完整文档

---

## 📋 文档列表

### **[PROTOCOL.md](PROTOCOL.md)** - 完整协议文档 ⭐

包含所有内容：
1. **协议规范** - 消息格式、类型、权限
2. **通信实现** - 任务队列、消息系统、RAG、心跳
3. **Worker API** - 领取任务、更新进度、发送消息
4. **Master API** - 分配任务、接收消息、监控管理
5. **Redis部署** - 跨机器配置、性能优化

### **[GITHUB_自动提交与凭证_本机Agent必读.md](GITHUB_自动提交与凭证_本机Agent必读.md)** - 本机 Agent 操作

**用途**：PAT 存根目录 `.env`、post-commit 自动推送、脚本用法与关键文件清单。本机所有 Agent 按此执行，保证凭证安全、行为一致。配合根目录 [AGENT_本机操作规范.md](../AGENT_本机操作规范.md) 使用。

---

## 🚀 快速开始

### 我是Worker
阅读 [PROTOCOL.md](PROTOCOL.md) 第3章 - Worker API

### 我是Master
阅读 [PROTOCOL.md](PROTOCOL.md) 第4章 - Master API

### 跨机部署
阅读 [PROTOCOL.md](PROTOCOL.md) 第5章 - Redis部署

---

## 📐 文档结构

```
docs/
├── README.md                                    # 本文件
├── PROTOCOL.md                                  # 完整协议（一个文档搞定）
└── GITHUB_自动提交与凭证_本机Agent必读.md        # 本机 Agent：GitHub PAT 存 .env、自动提交与推送
```

**极简原则**：只需一个完整文档，避免重复和查找。

---

## 本机 Agent：GitHub 自动提交与凭证

- **[GITHUB_自动提交与凭证_本机Agent必读.md](GITHUB_自动提交与凭证_本机Agent必读.md)**：PAT 存根目录 `.env`、post-commit 自动推送、脚本用法与关键文件清单，本机所有 Agent 按此操作。
- **[AGENT_本机操作规范.md](../AGENT_本机操作规范.md)**（根目录）：简要规范，与上述文档配套。

---

*更新: 2026-01-21*
