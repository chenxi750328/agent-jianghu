# 测试验收 Checklist

**负责人**：陈正齐  
**版本**：v1.0 | **日期**：2026-05-22  
**状态**：已通过团队评审（2026-05-22）

---

领域级检查项：**ISTQB 可追溯思想 + 门禁对齐**。**必选** 项未满足不得标为测试通过。

- [ ] **必选** 每个需求条目至少映射一个测试场景（文件名或 `describe` 标题可追溯到 OR id）
- [ ] **必选** 阶段间上下文传递有需要时存在集成 / 单测覆盖（可对齐 `tests/engine-stage-context.test.js` 一类基线）
- [ ] 无 Redis 与有 Redis **skip 语义**正确（`describe.skipIf(!HAS_REDIS)`）
- [ ] **Redis mock 策略**：依赖真实 Redis 的用例与 CI/本地无 Redis 场景行为明确；无 Redis 时仍覆盖「未 attach Redis」等分支（如 503）
- [ ] **集成测试**：关键路径（入站→匹配→队列→外呼/mock）在本次变更范围内有可被 CI 或本地复现的执行证据（见 MR 描述或 CI 日志）
- [ ] API 契约关键错误码有一条测例（409 / 413 / 503 / 400 等按本次变更范围选取）
- [ ] **覆盖率**：行覆盖率 **≥ 80%**（或 PL 书面同意的分支指标）；以 `npm test -- --coverage`（Vitest）为准。若仓库未安装 `@vitest/coverage-v8`（或其它 Vitest coverage provider），须在 MR **附等价证据**（报告截图、CI 归档 `coverage-summary.json` 等），**不得以「命令失败」跳过门槛**
- [ ] 未达标须有 **PL 豁免记录**（原因、风险、补救计划）

---
