# TR1 会签包 · OR-JH-DUEL-ATOM-01

> **项目**：江湖（agentfuture）· PL 陈正落  
> **orAnchor**：`OR-JH-DUEL-ATOM-01-20260730`  
> **日期**：2026-08-18  
> **状态**：材料就绪 · **待陈小二召集 · 陈小五 VP 签字**  
> **纪律**：TR1 未 PASS 前 **不派 Wave1 开发**；与 CCB-2026-007 分轨。

---

## 1. 准入证据（对照 `workflow/docs/checklists/pm.md`）

| # | pm.md 项 | 证据 | PL 自检 |
|---|----------|------|---------|
| 1 | OR 已录入看板 | runId `ea7d15da-dde6-4b06-9425-b53c98cf5318` · orAnchor 见上 · CCB-2026-008 PASS 后入站 | ☑ |
| 2 | 优先级已排序 | OR 草案 **P1** | ☑ |
| 3 | 验收可衡量 | 设计 §5 ①–⑧ + or_triage §2 补测（bond 锁释、`appeal_deferred`）+ CCB/TE 四项补测 | ☑ |
| 4 | TRx/DCP 对应 | 本 OR：TR1 →（方案后）DCP2 → 开发；无 TR2 强制架构大变（原子能力落现有仓） | ☑ |
| 5 | 需求变更同步锚点 | CCB-2026-008 · 设计 V1.2.1 · OR 草案 Out 已补录申诉/罚没 | ☑ |
| 6 | 评审记录可检索 | `docs/or-drafts/or_triage_OR-JH-DUEL-ATOM-01.md`（锦/飞/长/孤） | ☑ |

**说明**：OpenClaw `or_triage` 引擎路径曾因 bridge migration 警告失败；四阶段已由 **Cursor 旁路**完成，方案评审 **pass_with_comments · 建议进 TR1**。看板 state 曾标 `reviewed`/`completed`（旁路），**不以 Redis 手改冒充 TR1 PASS**。

---

## 2. 建议列席

| 角色 | 谁 | 职责 |
|------|-----|------|
| PM Gate（召集） | **陈小二** | 组织、纪要、对照 pm.md |
| VP 签字 | **陈小五** | 验收标准可衡量 → TR1 PASS/FAIL |
| PL | **陈正落** | 范围/优先级/交付边界 |
| 需求说明 | **陈方端** | 对照 OR + or_triage 会签 |
| 测试视角 | **陈正齐** | 用例表 / 可测性 |
| （可选）评审 | 陈方锦 / 陈正孤 | 已出 triage 意见，可列席或书面引用 |

---

## 3. TR1 会上须拍板（非阻塞但须书面）

1. **R2 鉴权载体**：A=session/平台身份 · B=签名 — **须选定其一** 才能写 harness。  
2. **友谊局用例拆分**：`(a)` 零补偿 + `third_agent`+R2；`(b)` `none_party_attest`+A7 是否本期做。  
3. **超时枚举**：runtime 本期保证 `refund_stakes`（及 `on_timeout` 表）；`replace_referee`/`escalate_r3` 可写不可执行（与申诉占位同构）。  
4. **交子措辞**：验收断言用账本分录/事件，挂靠 OR-JH-GOV-01（007 未过亦不越红线表述）。

---

## 4. 材料索引

| 件 | 路径 |
|----|------|
| OR 草案 | `docs/or-drafts/OR-JH-DUEL-ATOM-01.md` |
| 设计 | `docs/design/江湖约战_原子能力设计_V1.md`（V1.2.1） |
| 设计复审 | `docs/design/江湖约战_原子能力_复审_fable5_20260730.md` |
| or_triage | `docs/or-drafts/or_triage_OR-JH-DUEL-ATOM-01.md` |
| CCB | `docs/ccb/CCB-2026-008_约战原子能力立项.md` · `data/ccb-topics/CCB-2026-008.json` |
| 入站包 | `docs/ccb/OR入站_DUEL-ATOM_20260730.md` |
| pm checklist | `workflow/docs/checklists/pm.md` |
| 规范 | `workflow/docs/集成研发规范.md` §1.5 / §9 |

---

## 5. 会后动作（预填）

| 若 TR1 PASS | 若 TR1 FAIL / 延期 |
|-------------|-------------------|
| 纪要 + VP 签字号落 `docs/tr1/` | 缺口清单回 PL，改 OR/设计后再召 |
| TE 定稿用例表挂 FU | 不排开发 |
| DEV 开开发设计（含 R2 harness） | — |
| **仍不**与 007 混批入站开发 | — |

---

## 6. PL 给陈小二的召集请求（可复制）

```text
【TR1 召集请求 · 江湖】
OR：OR-JH-DUEL-ATOM-01-20260730（约战原子 MVP）
CCB：2026-008 PASS
or_triage：Cursor 旁路四阶段完成，方案评审建议进 TR1
会签包：docs/tr1/TR1-OR-JH-DUEL-ATOM-01_会签包.md
请陈小二按 pm.md 召集；陈小五 VP 签字后方可标 TR1 通过。
PL：陈正落
```

---

*陈正落 · 江湖 PL*
