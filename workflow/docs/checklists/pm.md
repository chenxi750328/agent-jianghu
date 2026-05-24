# 产品管理 Checklist

**workflow PL 收口**：陈正水（chenzhengshui）  
**Gate 召集与 TR 材料**：陈小二（跨项目 PM / PM Gate 管理员）  
**TR 最终 PASS / 基线验收**：**陈小五（副总裁）** — 见 `docs/副总裁角色章程_陈小五.md`  
**版本**：v1.2 | **日期**：2026-05-24  
**状态**：已与 `集成研发规范.md` §1.3、§9 对齐

## TR1 需求（必选）

- [ ] **必选** OR 已录入看板，来源标注准确
- [ ] **必选** 需求优先级已排序（P0/P1/P2）
- [ ] **必选** 验收标准已定义并可衡量（含失败标准；不得仅「完成即可」）
- [ ] **必选** TRx / DCP 检查点已对应本 OR 里程碑（见 `集成研发规范.md` §9）
- [ ] 需求变更已同步更新 OR 锚点 `orAnchor`
- [ ] 看板 OR 管理 Tab 列表与 API `/api/ors` 一致

## PM Gate（陈小二 · TR 组织）

- [ ] **必选** TR1 已召集：PM Gate + 评审 AG + PL + **测试或市场/用户视角（至少一席）**
- [ ] **必选** TR2（若涉及架构）已召集：含 **陈正秋（运维/DFX）** 确认 UC-06、bridge、拓扑
- [ ] TR/DCP 会议纪要可检索（看板 OR / Issue / `docs/`）
- [ ] **必选** 每次 spawn 后 `.pm-response` 含 `taskType=`、`agentId=`（与 `config/spawn-routing.json` 一致）
- [ ] **必选** `pm-spawn-gate.sh --pm-response …` 自检 PASS（或 VP 审计 PASS）
- [ ] **必选** 副总裁（陈小五）**VP 签字** PASS 后，方可标 TR 通过（PM 自报无效）
- [ ] 无 `redis-cli` 手改 `completed` / `derivedFeatureIds` 伪造验收（若发现则 TR 作废并记 `LESSONS.md`）
- [ ] `references/业界规范参考.md` §7 差距项有 owner 与关闭计划（或 PL 书面豁免）

## 路径 2 汇报（对总裁）

- [ ] 回复含 **【动作】【验收】【下一步】**
- [ ] 验收块含可复现证据：`curl …/api/ors`、`read OR_BASELINE`、quality/inspection 报告摘录
- [ ] 未满足 TR4A / 基线 PASS 标准时，结论仅 **进行中 / FAIL / 未验**，不得写 PASS
