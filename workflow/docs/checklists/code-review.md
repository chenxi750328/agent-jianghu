# 代码 Review Checklist

**负责人**：陈正飞  
**版本**：v1.0 | **日期**：2026-05-22  
**状态**：已通过团队评审（2026-05-22）

---

领域级检查项：**MR 合并前自检 + 评审抽查**。**false 不得合并** 的行在表中用 **必选** 标出。**AG 别名**：`cursor-agent`（协同以 `docs/AGENTS.md` 为准）。

- [ ] **必选** `scripts/ci-check.sh` 全通过（含浏览器端 JS 语法校验）
- [ ] **必选** `npm test` 本地 / Clean 目录全绿（与项目级门禁一致）
- [ ] **必选** `npm run lint`（或等价 eslint / 静态检查）在当前分支无新增阻断项
- [ ] 未引入明文密钥；环境变量仅从配置注入
- [ ] HTTP 分支已覆盖 `sanitizeSegment` / `path.resolve` **路径穿越防护**（参考 `/api/docs`）
- [ ] Redis `MULTI` / `exec` 失败路径有用户可见错误或日志
- [ ] **`dispatcher` / `bridge`**：`fetch` / `POST /spawn`、子进程 **`openclaw agent …` 的执行超时上限** 与环境变量对齐，且无无限挂起路径；失败后状态回写 Redis 与 DFX Checklist 容错约定一致
- [ ] **WebSocket**：若为内网或管理面暴露，须有网络层边界说明（VPC / 反代 / IP 白名单 / 鉴权）并与部署文档一致，避免误以为「仅后端可见」却无隔离
- [ ] **大 payload**：OR 正文、`context`、`task` / `message` 在 HTTP、Redis、bridge 各跳的 **截断 / 序列化一致性**（与 413、`maxLength`、OpenClaw 侧限制）已自检
- [ ] **并发幂等**：同类请求（重复 `POST /api/events`、重复投递阶段）不产生不可解释的双 run 或双边效应；若不能保证须文档化并接受 PL 风险评估
- [ ] **日志规范**：关键路径（引擎消费、dispatcher、bridge 子进程退出码）有可关联 `runId` / `orAnchor` 的结构化或可检索字段，避免敏感体全文落盘
- [ ] 不改变 `dispatcher` / `engine` / `status` 职责边界且无「顺手大重构」（除非单独 OR）

---
