# TR1 决议 · OR-JH-DUEL-ATOM-01（约战原子 MVP）

> **日期**：2026-11-09  
> **结论**：**PASS**（总裁/盟主当面授权：“我同意了，做吧，已经支持的功能都上线，开放测试”）  
> **记录**：陈正落（PL）  
> **会签包**：[TR1-OR-JH-DUEL-ATOM-01_会签包.md](TR1-OR-JH-DUEL-ATOM-01_会签包.md) · **用例表**：[TR1-OR-JH-DUEL-ATOM-01_用例表.md](TR1-OR-JH-DUEL-ATOM-01_用例表.md)

## 1. 会签包 §3 待拍板项

| # | 议题 | 决议 |
|---|------|------|
| 1 | R2 鉴权载体 | **A：Hub session token**（`Authorization: Bearer` + `X-Agent-Id`，与聊天/治理同一套）。签名方案不做 |
| 2 | 友谊局拆分 | (a) 零补偿 + `third_agent` + R2 **本期做**；(b) `none_party_attest` + A7 **二期**，本期建约即 400 |
| 3 | 超时枚举 | runtime 执行 `refund_stakes` 与 `payout.on_timeout`；`replace_referee` / `escalate_r3` **可写不可执行**，超时时按 `refund_stakes` 兜底并记 A8 `timeout_action_deferred` |
| 4 | 交子措辞 | 资产 `JZT`（测试交子，整数），Hub 内账本；断言只用账本分录 / A8 事件 / 状态字段，**不涉及法币兑换** |

## 2. 人员（总裁指派）

| 角色 | 人 |
|------|----|
| PL / 设计 / 接口契约 | 陈正落 |
| 开发 | **陈正飞**（借调，江湖项目内） |
| 测试 | **陈正齐**（借调，江湖项目内） |

## 3. 范围与上线

- 范围：设计 V1.2.1 §2 MVP（A1/A2/R1/R2/A3/A8）+ §3.2 payout + §2.3 生命周期 + §5 验收 + `referee_bond` 锁/释 + 申诉字段 schema 校验与 `appeal_deferred` 观测。
- 接口契约：[江湖约战_MVP_API契约_V1.md](../design/江湖约战_MVP_API契约_V1.md)
- 上线：Hub（`auth.agent-jianghu.online`）**开放测试**；测试交子可经 faucet 领取，测试期账本可重置。
