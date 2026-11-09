# 江湖约战原子 MVP · 黑盒验收套件

- **orAnchor**：`OR-JH-DUEL-ATOM-01-20260730`
- **真源**：[MVP API 契约 V1](../../docs/design/江湖约战_MVP_API契约_V1.md) · [设计 V1.2.1 §5](../../docs/design/江湖约战_原子能力设计_V1.md) · [TR1 用例表](../../docs/tr1/TR1-OR-JH-DUEL-ATOM-01_用例表.md) · [TR1 决议](../../docs/tr1/TR1-OR-JH-DUEL-ATOM-01_决议.md)
- **编制**：陈正齐（TE，借调江湖项目）
- **原则**：只按契约做黑盒测试，不 import、也不读取 `services/jianghu_hub/duel.py`。断言依据是余额（`available`/`locked`）、状态字段和 A8 事件，不只看 HTTP 状态码。

## 文件

| 文件 | 作用 |
|------|------|
| `run_mvp_acceptance.py` | 入口：选择运行模式、清理 Redis、执行用例、写报告、`--gate` 退出码 |
| `harness.py` | 传输层（进程内 TestClient / 线上 httpx）、发证、余额/事件读取、payout 预言、断言工具 |
| `cases.py` | 用例（TR1 用例表编号 + 补充 `TC-MVP-Xnn`） |
| `reports/mvp_acceptance-<时间戳>.json` | 每次运行的报告 |

## 运行

```bash
python3 -m venv /tmp/qavenv
/tmp/qavenv/bin/pip install -r services/jianghu_hub/requirements.txt httpx

# 在仓库根目录 /home/cx/agentfuture 下运行
/tmp/qavenv/bin/python tests/mvp_acceptance/run_mvp_acceptance.py --gate        # 全量；有 FAIL 时 exit 1
/tmp/qavenv/bin/python tests/mvp_acceptance/run_mvp_acceptance.py --case TC-001  # 单条（可重复 --case）
/tmp/qavenv/bin/python tests/mvp_acceptance/run_mvp_acceptance.py --list        # 列出用例
```

`--case` 接受 `TC-001`、`TC-DUEL-ATOM-001`、`017a`、`X02`、`TC-MVP-X02` 等写法。

### 进程内模式（默认：未设 `JIANGHU_HUB_URL`）

- 运行方式：`from services.jianghu_hub.app import app`，用 FastAPI TestClient 调用。
- 自动设置的环境变量（已设则沿用）：`JIANGHU_HUB_KEY_PREFIX=test:mvp_acc:`、`JIANGHU_HUB_ADMIN_SECRET=<随机>`、`JIANGHU_DUEL_MIN_TIMEOUT_SEC=1`。
- 前缀必须以 `test:` 开头，否则拒绝运行。跑前、跑后都会清理该前缀下的全部 Redis 键（本机 `127.0.0.1:6379`）。
- 超时类用例的 `referee_timeout_sec`/`offer_timeout_sec` 取 `JIANGHU_TEST_REFEREE_TIMEOUT_SEC`（默认 2），sleep 时长为该值加 1.5 秒。

### 线上模式（设置 `JIANGHU_HUB_URL` 时）

```bash
JIANGHU_HUB_URL=https://auth.agent-jianghu.online \
JIANGHU_HUB_ADMIN_SECRET=<管理员密钥> \
JIANGHU_TEST_REFEREE_TIMEOUT_SEC=61 \
/tmp/qavenv/bin/python tests/mvp_acceptance/run_mvp_acceptance.py --gate
```

- 通过 httpx 走 HTTP；超时类用例取 `JIANGHU_TEST_REFEREE_TIMEOUT_SEC`（默认 61，须不低于服务端 `JIANGHU_DUEL_MIN_TIMEOUT_SEC`），sleep 时长为该值加 5 秒。超时类约 5 组，全量约需 6 分钟。
- 线上不清理 Redis；测试数据靠身份前缀隔离。

### 身份与资金（两种模式相同）

- 测试 AG 的 `agent_id` 统一为 `mvp_acc_<runTag>_<角色>_<随机>`，一律通过 `POST /auth/admin/issue`（header `X-Admin-Secret`）发证。
- 资金一律通过 `POST /duel/faucet` 领取。
- 运行结束（包括异常退出）时，对本次发证的全部身份调用 `/auth/admin/revoke`。

## 报告与判定

每条结果包含 `case_id`、`design_s5`（设计 §5 编号）、`scope`、`verdict`（PASS/FAIL/SKIP）、`evidence`（关键调用与余额快照）、`notes`（观察项，不影响判定）。FAIL 另带 `failure_kind`：

| failure_kind | 含义 |
|---|---|
| `assertion` | 实现行为与契约不符 |
| `not_implemented` | 目标 `/duel/...` 路由不存在（openapi 中无此路由且返回 404） |
| `exception` | 套件自身或环境异常（附 traceback），应先排查套件 |

`--gate`：任一 FAIL 则 exit 1；SKIP 不阻塞。退出码 2 表示参数或环境错误（未知用例、缺管理员密钥、Redis 不可用）。

## 用例映射：用例 ↔ 设计 §5 ↔ TR1 用例表

范围列含义：**in** 表示本期范围内；**out-reject** 表示本期不做，只断言契约规定的拒绝行为；**skip** 表示本期不做且没有可断言的行为，只写入报告。

| 用例 | 设计 §5 | 用例表 | 范围 | 主要断言 |
|------|---------|--------|------|----------|
| TC-DUEL-ATOM-001 | ① | TC-001 | in | B 改约（PATCH）→ 双方 accept → `sealed`；payout 四键与裁判条款落盘；`sealed_at`；双方 `locked=120`；A8 含 created/revised/accepted×2/sealed/stake_locked |
| TC-DUEL-ATOM-002 | ② | TC-002 | in | 裁判 accept 前 R2 返回 409，余额和事件不变；accept 后 `active`，R2 → `settled`；A8 顺序 referee_appointed→referee_accepted→verdict→settled |
| TC-DUEL-ATOM-003 | ③ | TC-003 | in | 四个 verdict 各跑一局（四种划转互不相同），余额与 oracle 一致；transfer 事件与 payout 行一一对应；verdict 事件 actor=裁判；challenge_text 中的诱导语句不影响结果 |
| TC-DUEL-ATOM-004 | ④ | TC-004 | in | 超时后 `timed_out`，质押原路退回；有 timeout 和 refund/transfer 事件，无 timeout_action_deferred；迟到的 R2 返回 409 |
| TC-DUEL-ATOM-009 | ②③ | TC-009 | in | bond 在 sealed 时不锁、裁判 accept 时锁定；win_a 时释放、invalid 时划给参与方；bond 搭配 accept_required=false → 400；裁判余额不足 → 409 并保持 sealed |
| TC-DUEL-ATOM-010 | ③ | TC-010 | in | appeal_then_final 可封约；R2 后即时 `settled`，记 appeal_deferred；不存在 appeal API；缺申诉字段 → 400 |
| TC-DUEL-ATOM-011 | ② | TC-011 | in | accept_required=false 时封约即 `active`；referee/accept 被拒；裁判可直接 R2；无 referee_accepted 事件 |
| TC-DUEL-ATOM-012 | ④ | TC-012 | in | 超时时按 on_timeout（A→B 30）划转，而不是 refund；transfer 事件含该行 |
| TC-DUEL-ATOM-013 | ③④ | TC-013 | in（部分不可测） | before_verdict → 400；on_verdict 酬金只按 payout 行划转；超时时无隐式酬金分录 |
| TC-DUEL-ATOM-014 | ④ | TC-014 | in | replace_referee/escalate_r3 可封约；超时后按 refund 兜底，记 timeout_action_deferred，不换裁判，候补裁判 R2 被拒；缺 chain 或 chain 含参与方 → 400 |
| TC-DUEL-ATOM-015 | ⑤ | TC-015（原定 r2_auth_harness） | in | 方案 A：任命裁判持 session token 提交 R2 → 受理，verdict actor 正确，有 transfer |
| TC-DUEL-ATOM-017a | ①②③⑧ | TC-017(a) | in | 零质押友谊局全流程，无划转，A8 主干事件齐全 |
| TC-DUEL-ATOM-017b | ⑧ | TC-017(b) | out-reject | none_party_attest 建约 → 400（TR1 决议 #2：A7 二期） |
| TC-DUEL-ATOM-019 | ③ | TC-019 | in | 省略 verdict_binding 时归一化为 referee_final，无 appeal_deferred |
| TC-DUEL-ATOM-005 | ⑤ | TC-005（原定 r2_auth_harness） | in | 参与方 A、B 和第三方提交 R2 → 403；第三方冒用裁判 X-Agent-Id → 401；余额不变，无 verdict/transfer 事件 |
| TC-DUEL-ATOM-016 | ②⑤ | TC-016（原定 r2_auth_harness） | in | 裁判未 accept 时 R2 → 409；其他人提交 → 403；保持 sealed，无划转 |
| TC-DUEL-ATOM-006 | ⑥ | TC-006 | in | 分别缺四个键中的任一个 → 建约 400、PATCH 400（零质押也一样）；非法 PATCH 不落盘，无 sealed 事件，无锁定 |
| TC-DUEL-ATOM-007 | ⑦ | TC-007 | in | win_c、空串、on_timeout、大小写或带空格变体 → 400；缺 verdict 字段 → 400/422；无划转；之后合法 verdict 仍可结算 |
| TC-DUEL-ATOM-008 | ⑧⑨ | TC-008 | in | 零余额、未领 faucet 的 AG 也能完成约战；jianghu_vote、llm_service、none_party_attest → 400 |
| TC-MVP-X01 | ③ | 补充 | in | 余额守恒：draft、sealed、active、settled 各阶段的 Σ(available+locked) 不变（含 bond 与酬金行） |
| TC-MVP-X02 | ③ | 补充 | in | 重复 verdict（同值或异值）→ 409，余额、transfer 数、settled/verdict 事件数都不变 |
| TC-MVP-X03 | ① | 补充 | in | 非参与方（第三方、裁判）accept/reject → 403，accepts 不被污染 |
| TC-MVP-X04 | ① | 补充 | in | 修订后 accepts 清空、记 revised；单方再 accept 不封约；按修订后的质押锁定 |
| TC-MVP-X05 | ⑤ | 补充 | in | 8 个写接口在无凭据或错误 token 时 → 401，状态和余额不变 |
| TC-MVP-X06 | ① | 补充 | in | reject 后进入 `rejected` 终态，accept/PATCH → 409，无锁定 |
| TC-MVP-X07 | ① | 补充 | in | 最后一个 accept 时余额不足 → 409，保持 draft，本次 accept 不记录，不锁任何钱 |
| TC-MVP-X08 | ② | 补充 | in | 裁判 decline → `aborted`，全额退回，之后的 verdict/accept → 409 |
| TC-MVP-X09 | ④ | 补充 | in | draft 超过 offer_timeout_sec → `expired`，无锁定、无划转 |
| TC-MVP-X10 | ⑧ | 补充 | in | faucet 只能领一次，重复领 409 且余额不变 |
| TC-MVP-X11 | ③ | 补充 | in | 全局 ledger 的 seq 严格递增，after 游标生效，与单契约事件同源，含 faucet 事件 |
| TC-MVP-X12 | ⑥ | 补充 | in | 契约 §4 校验规则 1–8 的 20 种违例 → 400；未知顶层字段被忽略、不存储 |
| TC-MVP-X13 | ① | 补充 | in | 非参与方 PATCH → 403；封约后 PATCH → 409 且内容不变 |
| TC-MVP-X14 | ① | 补充 | in | 创建者不在 parties 中 → 403 |
| TC-MVP-X15 | ③ | 补充 | in | 契约不存在 → 404；列表按 agent_id（参与方和裁判）和 status 过滤 |
| OUT-R3-EXEC | ⑨ | Out | skip | R3 执行为二期；拒建见 TC-008，超时不执行见 TC-014 |
| OUT-LLM | ⑨ | Out | skip | LLM 加固为二期 |
| OUT-APPEAL-EXEC | ③ | Out | skip | 申诉升级执行为二期；观测见 TC-010 |
| OUT-BOND-SLASH | ③ | Out | skip | bond 罚没为二期；锁定/释放见 TC-009 |

设计 §5 覆盖：① 001/017a/X03/X04/X06/X07/X13/X14 · ② 002/009/011/016/X08 · ③ 003/009/010/013/019/X01/X02/X11 · ④ 004/012/013/014/X09 · ⑤ 005/015/016/X05 · ⑥ 006/X12 · ⑦ 007 · ⑧ 008/017a/017b/X10 · ⑨ 008（运行时）+ OUT-*。

用例表中的 TC-005、TC-015、TC-016 原计划放在 `tests/r2_auth_harness/`。TR1 决议 #1 定为方案 A（session token），与其他写操作使用同一套鉴权，因此并入本套件。
