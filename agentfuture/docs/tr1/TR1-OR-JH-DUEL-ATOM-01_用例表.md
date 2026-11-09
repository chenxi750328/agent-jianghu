# TR1 用例表 · OR-JH-DUEL-ATOM-01

> **orAnchor**：`OR-JH-DUEL-ATOM-01-20260730`  
> **设计真源**：`docs/design/江湖约战_原子能力设计_V1.md`（V1.2.1）§5  
> **FU 真源**：`docs/or-drafts/or_triage_OR-JH-DUEL-ATOM-01.md` §3  
> **编制**：陈正齐（TE）· 2026-08-18  
> **状态**：草案 · 待 TR1 会签拍板（R2 鉴权 A|B、友谊局 (b)、超时枚举 runtime 边界）

---

## 0. 范围与 gate 约定

| 项 | 约定 |
|----|------|
| **In** | A1/A2/R1/R2/A3/A8；`payout` 四键；裁判生命周期；R2 鉴权 harness；`referee_bond` **锁/释**；申诉字段 schema 校验 + `appeal_deferred` 观测 |
| **Out** | 买票主流程、R3 实现、LLM 加固、申诉升级执行、`referee_bond` 复议罚没；`replace_referee`/`escalate_r3` **runtime 不执行**（sealed 可写） |
| **断言口径** | 账本分录 / A8 事件 / 状态机字段；**不写**可兑换法币表述（挂靠 OR-JH-GOV-01） |
| **gate 挂点** | `tests/mvp_acceptance/` 或等价 harness，`run_mvp_acceptance --gate`；R2 鉴权独立子目录 `tests/r2_auth_harness/` |
| **TR1 待定项** | R2 鉴权载体 **A（session token）\| B（签名）** 未定稿 → 相关用例前置标 **「TR1 拍板后冻结」** |

### 0.1 用例 ↔ 设计 §5 映射

| 设计 §5 | 方向 | 本表用例 |
|---------|------|----------|
| ① | 正向 | TC-001、TC-017(a) |
| ② | 正向 | TC-002、TC-011 |
| ③ | 正向 | TC-003、TC-009 |
| ④ | 正向 | TC-004、TC-012、TC-013 |
| ⑤ | 负向 | TC-005、TC-016 |
| ⑥ | 负向 | TC-006 |
| ⑦ | 负向 | TC-007 |
| ⑧⑨ | 范围 | TC-008 |

---

## 1. 正向用例

### TC-001 · 补偿局改约 sealed（§5-①）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-001` |
| **关联 FU** | `FU-E2E-STAKE`、`FU-A1`、`FU-A2`、`FU-PAYOUT-VALID` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-001` |
| **前置** | 参与方 A/B AG 可用；契约含 `stakes[]`（双方各锁定量交子/积分）、完整 `payout` 四键（`win_a`/`win_b`/`draw`/`invalid`）、`referee_mode=third_agent`、`referee_id`、裁判生命周期字段 |
| **步骤要点** | 1. A 创建 charter 草稿并写入机读字段 2. 双方 Propose/Accept 3. 校验进入 `sealed` |
| **期望** | 状态 = `sealed`；A8 有 `sealed` 事件；`validate_charter` 通过；四键与 `stakes[]` 齐备 |

---

### TC-002 · 裁判 Accept 后门控 R2（§5-②）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-002` |
| **关联 FU** | `FU-R1`、`FU-R2`、`FU-E2E-STAKE` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-002` |
| **前置** | 已 sealed 契约；`referee_accept_required=true`；`referee_id` 已指定；**R2 鉴权方案 TR1 拍板后冻结** |
| **步骤要点** | 1. R1 写入任命 2. 裁判显式 Accept 3. 任命生效后提交 R2 |
| **期望** | Accept 前 R2 拒收（见 TC-016）；Accept 后 R2 受理；A8 顺序含 `appoint` → `referee_accept`（或等价）→ `verdict` |

---

### TC-003 · R2 verdict → A3 严格划转（§5-③）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-003` |
| **关联 FU** | `FU-R2`、`FU-A3`、`FU-A8`、`FU-E2E-STAKE` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-003` |
| **前置** | sealed + 裁判任命生效；`payout` 四键各含明确 `{from, to, amount\|remainder}`；**R2 鉴权方案 TR1 拍板后冻结** |
| **步骤要点** | 对 `verdict ∈ {win_a, win_b, draw, invalid}` **各跑一轮**（可参数化 4 子用例）：任命裁判提交对应 verdict + 理由 |
| **期望** | A3 **仅**执行 `payout[verdict]` 指令列表；账本分录与契约一致；A8 有 `verdict` + `transfer`；**不**解析 `challenge_text` |

---

### TC-004 · 裁判超时 refund_stakes（§5-④）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-004` |
| **关联 FU** | `FU-REF-LIFE`、`FU-A3`、`FU-A8` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-004` |
| **前置** | sealed + stakes 已锁；**无** `payout.on_timeout`；`referee_timeout` 设为可触发短时限；`referee_timeout_action=refund_stakes` |
| **步骤要点** | 1. 任命生效 2. 等待/注入超时 3. 不提交 R2 |
| **期望** | 触发超时兜底；参与方 stakes **原路退回**；A8 有 `timeout` + 对应 `transfer`；契约终局（无悬挂锁） |

---

### TC-009 · referee_bond 锁定与释放（or_triage §2 补测）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-009` |
| **关联 FU** | `FU-REF-LIFE`、`FU-A3`、`FU-A8` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-009` |
| **前置** | sealed 契约含 `referee_bond.amount`；`payout[win_a]`（或所选 verdict）含 bond 释放/划转指令 |
| **步骤要点** | 1. sealed 后 bond 走 A3 **锁定** 2. 任命裁判 R2 提交 verdict 3. 查 bond 账本分录 |
| **期望** | sealed 后 bond 锁定记录存在；R2 后 bond 按 `payout[verdict]` **释放或划转**；A8 `transfer` 可查；**不测**「复议推翻罚没」（Out） |

---

### TC-011 · referee_accept_required=false 即 sealed 生效（accept=false 补测）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-011` |
| **关联 FU** | `FU-R1`、`FU-R2` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-011` |
| **前置** | `referee_accept_required=false`；sealed 后 `referee_id` 已写入；**R2 鉴权方案 TR1 拍板后冻结** |
| **步骤要点** | 1. 双方 sealed **不**调用裁判 Accept 2. 任命裁判直接提交 R2 |
| **期望** | R1 在 sealed 时即生效；R2 受理；A8 **无** `referee_accept` 事件；契约可见「失联风险自担」语义（字段快照） |

---

### TC-012 · on_timeout 优先于 referee_timeout_action（CCB/TE 补测）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-012` |
| **关联 FU** | `FU-REF-LIFE`、`FU-A3`、`FU-PAYOUT-VALID` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-012` |
| **前置** | sealed；**同时**存在 `payout.on_timeout`（自定义划转，与 `refund_stakes` 默认**不同**）和 `referee_timeout_action=refund_stakes` |
| **步骤要点** | 注入裁判超时；不提交 R2 |
| **期望** | 划转**严格按** `payout.on_timeout`；**不**执行 `referee_timeout_action` 默认语义；A8 `timeout` payload 标明 verdict_key=`on_timeout`（或等价） |

---

### TC-013 · 预付酬金默认不追回（CCB/TE 补测）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-013` |
| **关联 FU** | `FU-REF-LIFE`、`FU-A3` |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-013` |
| **前置** | `referee_fee={ amount, pay_when: before_verdict, from: … }`；契约**未**显式写超时追回条款；随后触发裁判超时（无 `on_timeout` 或 `on_timeout` 不含酬金追回） |
| **步骤要点** | 1. sealed 后按约定时点预付酬金 2. 超时兜底 |
| **期望** | 已付酬金**保留在裁判侧**（默认不追回）；stakes 按 `referee_timeout_action` 或 `on_timeout` 处理；无隐式追回分录 |

---

### TC-015 · R2 鉴权 appointed 正向（harness）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-015` |
| **关联 FU** | `FU-R2`、`FU-NEG-R2-AUTH`（正向子集） |
| **方向** | 正向 |
| **gate** | `r2_auth_harness --case appointed_ok --gate` |
| **前置** | **TR1 拍板后冻结**鉴权载体（A=session token \| B=签名）；已生效 `referee_id` |
| **步骤要点** | `submit_verdict(charter_id, verdict, reason, auth_ctx)` 其中 `auth_ctx.principal` = 已任命裁判且绑定证明有效 |
| **期望** | 返回 ok/200；A3 被调用；A8 有 `verdict` |

---

### TC-017(a) · 友谊局：零补偿 + third_agent + R2（会签包 §3-2）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-017a` |
| **关联 FU** | `FU-E2E-FRIENDLY`（主路径） |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-017a` |
| **前置** | 零 `stakes[]` / 零补偿；`referee_mode=third_agent`；仍须完整 `payout` 四键（可为零划转指令）；**R2 鉴权方案 TR1 拍板后冻结** |
| **步骤要点** | 改约 sealed → R1 → R2 verdict → 查 A8 |
| **期望** | 全流程无固定踢馆/买票脚本介入；A3/A8 可查；无多余划转 |

---

### TC-017(b) · 友谊局：none_party_attest + A7（可选 · 待 TR1）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-017b` |
| **关联 FU** | `FU-E2E-FRIENDLY`（旁路 · **可选**） |
| **方向** | 正向（若本期纳入） |
| **gate** | `mvp_acceptance --case TC-017b`（**仅当 TR1 拍板纳入时挂 gate**） |
| **前置** | **可选 / 本期是否做待 TR1**；`referee_mode=none_party_attest`；走 A7 互认路径，**非**外部 R2 |
| **步骤要点** | 双方 sealed → 各方 `party_attest` 提交 result + 签名 |
| **期望** | 无 R1/R2 外部裁判；A8 有互认事件；终局状态一致。**若 TR1 裁定不做**：本用例标 **SKIP / Out**，不挂 gate |

---

### TC-010 · appeal_deferred 观测（or_triage §2 补测）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-010` |
| **关联 FU** | `FU-A8`、`FU-A2`（schema 校验） |
| **方向** | 正向（观测型 · 非申诉执行） |
| **gate** | `mvp_acceptance --case TC-010` |
| **前置** | charter 显式写 `verdict_binding=appeal_then_final`、`appeal_window`（合法正值）、`appeal_escalation`（schema 合法） |
| **步骤要点** | 1. validate + sealed 2. 走完 R2 终局路径 |
| **期望** | sealed **允许**；运行时**无**申诉窗计时、**无** `appeal` API；R2 后**即终局**；A8 写入 `appeal_deferred`（payload 标明「契约声明申诉，MVP 不执行」） |

---

### TC-019 · verdict_binding 省略默认 referee_final

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-019` |
| **关联 FU** | `FU-A1`（`normalize_defaults`） |
| **方向** | 正向 |
| **gate** | `mvp_acceptance --case TC-019` |
| **前置** | charter **未写** `verdict_binding` |
| **步骤要点** | validate → sealed → R2 |
| **期望** | 归一化后 `verdict_binding=referee_final`；R2 后直接终局；**无** `appeal_deferred`（除非显式 appeal 字段） |

---

## 2. 负向用例

### TC-005 · 非任命者提交 R2（§5-⑤）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-005` |
| **关联 FU** | `FU-NEG-R2-AUTH` |
| **方向** | 负向 |
| **gate** | `r2_auth_harness --case non_appointed --gate` |
| **前置** | sealed + 任命 `referee_id=R_ref`；**R2 鉴权方案 TR1 拍板后冻结** |
| **步骤要点** | 分别以参与方 A、参与方 B、未任命第三方 AG 提交 R2（各带对应 auth_ctx） |
| **期望** | 全部拒收；**零** A3 `transfer`；A8 记 `verdict_rejected`（或等价拒收事件）；transfer 事件计数 = 0 |

---

### TC-016 · 裁判未 Accept 时提交 R2（§5-② 负向）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-016` |
| **关联 FU** | `FU-R1`、`FU-NEG-R2-AUTH` |
| **方向** | 负向 |
| **gate** | `r2_auth_harness --case not_accepted --gate` |
| **前置** | `referee_accept_required=true`；已 R1 写入任命但**未** Accept；**R2 鉴权方案 TR1 拍板后冻结** |
| **步骤要点** | 任命裁判（或冒充者）提交 R2 |
| **期望** | 拒收；无 A3；A8 拒收事件 |

---

### TC-006 · payout 缺键拒 sealed（§5-⑥）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-006` |
| **关联 FU** | `FU-NEG-PAYOUT-SEAL`、`FU-PAYOUT-VALID` |
| **方向** | 负向 |
| **gate** | `mvp_acceptance --case TC-006` |
| **前置** | 契约含胜负注或 `stakes[]` 托管 |
| **步骤要点** | 分别构造缺 `win_a` / 缺 `win_b` / 缺 `draw` / 缺 `invalid` 的 draft，尝试 sealed |
| **期望** | A2 **不得**进入 `sealed`；`validate_charter` 返回 reject_reason；A8 无 `sealed` |

---

### TC-007 · 未知 verdict 键拒收（§5-⑦）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-007` |
| **关联 FU** | `FU-NEG-VERDICT`、`FU-A3` |
| **方向** | 负向 |
| **gate** | `mvp_acceptance --case TC-007` |
| **前置** | sealed + 裁判任命生效；**R2 鉴权方案 TR1 拍板后冻结** |
| **步骤要点** | 提交 `verdict` 不在 `payout` 键集合中（如 `win_c` 或空） |
| **期望** | 拒收裁决；**零** A3 划转；A8 拒收记录 |

---

### TC-008 · 范围纪律：无买票主流程 / R3·LLM 不验收（§5-⑧⑨）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-008` |
| **关联 FU** | `FU-NEG-SCOPE` |
| **方向** | 负向（静态 / 范围） |
| **gate** | `mvp_acceptance --case TC-008 --gate` |
| **前置** | 仓库主路径代码可检索 |
| **步骤要点** | 1. 静态扫描主流程：无「必须买票才能约战」硬编码 2. 确认无 R3 投票执行模块、无 LLM 预言机加固验收项入本期 gate |
| **期望** | 扫描/清单 PASS；`jianghu_vote`/`llm_service` 仅 schema 占位，runtime 无 R3/加固路径 |

---

### TC-014 · 超时枚举 replace_referee / escalate_r3 runtime Out（CCB/TE 补测）

| 字段 | 内容 |
|------|------|
| **id** | `TC-DUEL-ATOM-014` |
| **关联 FU** | `FU-REF-LIFE`、`FU-PAYOUT-VALID` |
| **方向** | 负向（runtime 不可达 · schema 可写） |
| **gate** | `mvp_acceptance --case TC-014` |
| **前置** | charter 写 `referee_timeout_action=replace_referee`（含候补链）或 `escalate_r3`；schema 校验规则满足 |
| **步骤要点** | 1. sealed **应通过** validate 2. 注入裁判超时 |
| **期望** | sealed OK；runtime **不**执行换裁判 / R3 升级；行为降级为文档声明之 MVP 边界（与申诉占位同构：可写不可执行）；**不**要求全枚举划转正确性 — 仅断言未启动 replace/R3 副作用 |

---

## 3. 用例索引（按 FU）

| FU | 用例 id |
|----|---------|
| `FU-A1` | TC-001、TC-019 |
| `FU-A2` | TC-001、TC-006、TC-010 |
| `FU-PAYOUT-VALID` | TC-001、TC-006、TC-012、TC-014 |
| `FU-R1` | TC-002、TC-011、TC-016 |
| `FU-R2` | TC-002、TC-003、TC-005、TC-007、TC-011、TC-015、TC-016 |
| `FU-A3` | TC-003、TC-004、TC-009、TC-012、TC-013 |
| `FU-A8` | TC-003、TC-004、TC-009、TC-010 |
| `FU-REF-LIFE` | TC-004、TC-009、TC-011、TC-012、TC-013、TC-014 |
| `FU-NEG-R2-AUTH` | TC-005、TC-015、TC-016 |
| `FU-NEG-PAYOUT-SEAL` | TC-006 |
| `FU-NEG-VERDICT` | TC-007 |
| `FU-NEG-SCOPE` | TC-008 |
| `FU-E2E-STAKE` | TC-001、TC-002、TC-003 |
| `FU-E2E-FRIENDLY` | TC-017a、TC-017b（可选） |

---

## 4. TR1 会签待拍板项（阻塞 harness 冻结）

| # | 议题 | 影响用例 | 建议 |
|---|------|----------|------|
| 1 | R2 鉴权 A \| B | TC-002、003、005、007、011、015、016、017a | 会签首日书面选定；选定后更新本表前置「TR1 拍板后冻结」→ 具体方案 |
| 2 | 友谊局 (b) `none_party_attest`+A7 | TC-017b | 纳入则挂 gate；不纳入则标 SKIP |
| 3 | 超时枚举 runtime | TC-014 | 确认仅 `refund_stakes` + `on_timeout` 可执行 |
| 4 | 交子措辞 | 全部 | 断言仅用账本分录/事件 |

---

## 5. 最小 gate 集（TR1 PASS 前须绿）

```
run_mvp_acceptance --gate          # TC-001～004、006～013、017a、019
r2_auth_harness --gate             # TC-005、015、016
# TC-017b：TR1 裁定后决定是否加入
# TC-014：schema 可写 + runtime Out 观测
```

---

*陈正齐 · 江湖 TE · TR1 用例表草案*
