# DFX Checklist

**负责人**：陈正秋  
**版本**：v1.0 | **日期**：2026-05-22  
**状态**：待团队评审

> DFX = Design for X，涵盖系统的非功能质量属性。业界参考：ISO 25010 质量模型、华为 DFx 体系（性能/可靠性/可用性/可维护/可测试/安全/可演进/可服务）。

---

## 可观测性

- [ ] journald 关键日志字段可关联 `runId` / `orAnchor`
- [ ] Redis `state`、`error`、`stageIndex` 可在看板或 API 中解释当前排队状态
- [ ] 看板 `run_init` / `run_update` WebSocket 广播可刷新；断线重连已验证

## 审计

- [ ] OR 状态变更有持久化可追溯（`updatedAt` 等字段）
- [ ] 删除操作须有审计记录（结构化日志或 Redis 审计流）
- [ ] 关键操作（删除 run、修改状态）需二次确认

## 性能

- [ ] API 响应时间有基准（P50/P99），看板首次加载 < 500ms
- [ ] Redis 操作有超时上限，不因外呼堵塞主循环
- [ ] Bridge spawn 超时有明确上限（当前 120s），超时后正确处理

## 可用性

- [ ] workflow-engine service 有 systemd 自动重启守护
- [ ] Redis 断连时引擎可降级（看板仍可渲染无数据状态）
- [ ] 飞书告警在关键服务不可用时自动触发

## 可靠性

- [ ] 阶段执行失败有重试机制（默认 3 次），重试耗尽后进入死信队列
- [ ] Redis 数据有 RDB/AOF 持久化（至少每天一次落盘）
- [ ] Bridge 调用失败不会丢失队列任务（死信可人工重投）

## 可扩展

- [ ] 规则通过 `rules/*.json` 热加载，新增规则无需改代码
- [ ] AG 变更不影响引擎核心循环（agentId 仅作为配置项）
- [ ] 看板新增 Checker 类型无需重构前端框架

## 可维护

- [ ] 错误日志包含 `runId` / `stageName` 可直接定位
- [ ] `journalctl -u workflow-engine -f` 可实时排障
- [ ] 运维手册覆盖：启动/停止/重启/日志/Redis 连接诊断
- [ ] 架构文档与实际代码一致（`docs/ARCHITECTURE.md`）

## 可测试

- [ ] `npm test` 全通过（CI 门禁）
- [ ] Redis 不可用时有能力跳过集成测试
- [ ] 覆盖率 ≥80%（或等价证据）
- [ ] 每个关键 API 有对应的测试用例

## 安全

- [ ] API 请求体校验与长度限制（`sanitizeSegment`）
- [ ] 文件读取接口防目录穿越（`path.resolve` 基线）
- [ ] Bridge `/spawn` 不得公网暴露，需内网/安全组收口
- [ ] 敏感信息不在日志中明文输出

## 可演进

- [ ] 新增 checklist 领域无需改集成研发规范主框架
- [ ] AG 后端模型可独立升级（不影响工作流调度）
- [ ] `LESSONS.md` 机制允许从缺陷驱动规范演进
- [ ] 双模型并发巡检方案（OR-PATROL-01）支持本地模型持续改进

## 可服务

- [ ] systemd unit 配置标准化（`systemctl status/start/stop/restart`）
- [ ] 飞书告警在关键服务不可用时自动触发
- [ ] 死信队列支持人工介入后重投
- [ ] 部署文档与实际环境一致（端口、Redis 地址、systemd 命名）

---

### 对照表

| 维度 | 指标 | 验证方式 |
|------|------|---------|
| 性能 | P50 < 500ms | 本地压测 / 看板实测 |
| 可用性 | 故障后 5s 自动恢复 | systemd restart |
| 可靠性 | 重试 3 次后入死信 | stage_dead_letter 有数据 |
| 可扩展 | 新增规则零代码 | rules/ 下加 JSON 即可 |
| 可维护 | 错误可定位到 runId | journalctl 搜索 |
| 可测试 | 覆盖率 ≥80% | `npm test -- --coverage` |
| 安全 | 无公网暴露 + 输入校验 | 安检巡检 |
| 可演进 | checklist 独立于主框架 | 本文件不依赖集成研发规范 |
| 可服务 | systemd 标准运维 | `systemctl status` 可做 |
