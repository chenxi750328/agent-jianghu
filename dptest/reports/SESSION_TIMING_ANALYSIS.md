# 会话耗时归因分析报告（陈小九-QW 会话）

> 分析人：陈小九（DP 侧，chenxiaojiu@vcompany.local）
> 分析对象：`session-781207bb`（QW 会话，模型 ollama/qwen3.8:27b-64k）
> 分析时间：2026-09-15 · 数据窗口：最近 4 小时（34,814 个事件）
> 工具：`tools/sessmon.py`（实时状态）、`tools/sess-timeline.py`（事后归因）

## 0. 结论摘要

| 耗时源 | 实测占用 | 是否阻塞主会话 | 可否消除 |
|---|---|---|---|
| **① 上下文压缩（compaction）** | **32.7 分钟**（2 次：13.4 + 19.2 分钟） | ✅ 独占 agent，**期间零输出** | ✅ 换云端快模型总结 → 秒级 |
| **② `job_output(wait:true)` 阻塞等待** | **9.4 分钟**（289s/106s/94s/42s/33s） | ✅ 前台阻塞 agent step | ✅ 改用默认非阻塞读 + 完成通知 |
| ③ 其他工具（bash/proxy 等） | ~3 分钟 | — | — |
| ④ 本地 27B 生成 | ~19 分钟（粗略，含等待） | — | 换小档/云端模型 |

**双方说法核对**：
- 「压缩是元凶」→ **成立**（32.7 分钟，最大单块，19.2 分钟那次全程无输出）
- 「是调用 Cursor 导致」→ **部分成立**：直接 cursor 调用仅 0.7 分钟（10 次），但**等待 cursor/gemini/opus 后台任务的 `job_output` 阻塞**占 9.4 分钟（第二位）。QW 把"等待后台对比任务"的体感归因给了 cursor，方向部分正确，但量级被压缩掩盖。

---

## 1. 为什么"子任务并发"仍会让主会话停住

这是本次分析最关键的问题。**子任务并发 ≠ 主会话不被阻塞**，两者是不同层面：

### 机制

```
子任务（bash 后台 job / cursor-agent / gemini / opus 对比任务）
   └─ 确实在后台并发执行 ✅

但主 agent 的"工具调用"是同步语义：
   agent 循环 → step → 调用 job_output(wait: true) → ⛔ 阻塞在此
                                      ↑
                       期间 agent 不能再规划、不能响应新输入、
                       step 不结束、turn 不结束 → 界面"停住"
```

`job_output` 的官方语义（`dsh-tool-jobs` README）：

> `job_output(job_id, wait?, timeout_ms?)` **reads without blocking by default**.
> `wait: true` waits up to the configured cap and leaves a still-running job alive on timeout.

- **默认是非阻塞读**（立刻返回当前输出）
- `wait: true` 才是阻塞等待，且**单次等待有硬上限**（默认 `maxWaitTimeoutMs` = **10 分钟**，模型传入更大的 `timeout_ms` 会被 clamp 下来）

### 实测证据（QW 会话）

```
10:58:57  job_output {"job_id":"bash-5","wait":true,"timeout_ms":900000}   → 阻塞 289.5s
11:05:13  job_output {"job_id":"bash-6","wait":true,"timeout_ms":1200000}  → 阻塞 106.3s
10:55:23  job_output {"job_id":"bash-4","wait":true,"timeout_ms":120000}   → 阻塞  93.7s
11:37:11  job_output {"job_id":"bash-8","wait":true,"timeout_ms":420000}   → 阻塞  42.0s
11:36:25  job_output {"job_id":"bash-8","wait":true}                       → 阻塞  33.0s
```

注意传入的 `timeout_ms` 是 15 分钟 / 20 分钟——**被 clamp 到 10 分钟**。若任务当时未完成，agent 会白等满上限。

### 更好的用法（DSH 已提供机制）

`dsh-tool-jobs` 有**完成通知**（Completion notices）：

> An unreported completion delivers `background job <id> ... finished` to the exact owner.
> A busy owner is injected: the notice joins the next-step inbox... An idle owner is instead woken with a follow-up turn.

即：**任务完成会自动通知 agent**（busy 时注入下一步 inbox，idle 时唤醒新 turn）。
所以正确模式是：

```
启动后台任务 → job_output(job_id)          # 默认非阻塞，看当前进度
             → 继续做别的事（不要干等）
             → 收到完成通知 / 下个 step 自然收到结果 → 再读一次取全量
```

而不是 `wait: true` + 大 timeout 阻塞等待。

---

## 2. 压缩为什么占 32.7 分钟（最大块）

### 事件级证据

```
10:37:30 compaction/start → 10:50:56 compaction/end    13.4 分钟
11:15:49 compaction/start → 11:35:03 compaction/end    19.2 分钟   ← 期间无任何其他事件
```

静默块扫描（相邻事件间隔 >30s）最长的两条就是压缩：

```
11:15:49 --1154s--> 11:35:03   [during compaction → compaction/summary]
```

### 原因

DSH 的压缩是两段式：

1. **软件裁剪（pruner）**：重写超大工具结果（头+省略标记+尾），**毫秒级、不调模型**
2. **LLM 摘要**：若裁剪后仍超阈值 → 调模型读**全量历史**、写摘要

QW 会话工具调用多（322 次）、工具结果大 → 裁剪后仍超阈值 → **每次都落到第 2 段**，而第 2 段用的是**本地 qwen**（50K 历史 prefill + 生成 20–36K 字符摘要）→ 每次 6–19 分钟，且干一会活又超 → 反复触发（4 小时内 12 次压缩事件、其中 2 次落在窗口内）。

### 可消除性

把**摘要模型换成云端**（如 Cursor 订阅内的 grok-4.6，零边际成本；或 deepseek-v4-flash），同等工作量**秒级完成** → 32.7 分钟可压缩到 1 分钟以内。
（此改动属于 DSH/DP 侧配置，本次分析未擅自动手，待批准。）

---

## 3. 给 QW 的可执行建议

| # | 建议 | 收益 |
|---|---|---|
| 1 | 后台任务用 `job_output(job_id)` **默认非阻塞**读，靠完成通知收结果；避免 `wait:true` + 大 `timeout_ms` | 消除 9.4 分钟阻塞 |
| 2 | 若必须等待，`timeout_ms` 设小（如 30–60s）轮询，中间穿插其他 step | 不再单点卡满 10 分钟上限 |
| 3 | 长任务批量派发时，一次启动多个 job 后用 `job_list()` 总览，逐个非阻塞读 | 并发收益真正落地 |
| 4 | 单轮工具结果避免超长（大输出重定向到文件，只读摘要/头尾） | 降低压缩触发频率 |
| 5 | 长会话适时主动 `/compact`（而非等自动触发），或开新会话 | 避免阈值边缘反复压缩 |

## 4. 本次分析的工具（可自行使用）

```bash
python3 tools/sessmon.py                    # 实时：当前阶段 + 各阶段已耗时（每 5s 刷新加 --watch）
python3 tools/sessmon.py 781207bb           # 指定会话
python3 tools/sessmon.py --list             # 会话列表
python3 tools/sess-timeline.py 781207bb --hours 4   # 事后归因：压缩/工具/生成 各占多少
```

**已知盲点**（后续可补）：`job_output` 的等待目前归类为"工具执行中"，看不出是在等 cursor/gemini/opus 哪个后台任务。需要的话我加一层 job 内容标注。

---

## 5. 附：原始数据（最近 4 小时）

```
事件总数 34,814

压缩:      12 次事件 / 窗口内 2 次完整区间 = 32.7 分钟
  10:37:30 → 10:50:56   13.4 min
  11:15:49 → 11:35:03   19.2 min

工具调用:  40 次 = 12.4 分钟
  job_output 289.5s / 106.3s / 93.7s / 42.0s / 33.0s（共 9.4 min，均在等后台任务）
  bash       79.4s / 28.0s / 25.9s（proxy/网络排查等）
  CURSOR 相关 10 次 = 0.7 分钟

模型生成:  按 step 首末 chunk 估算 ≈ 19.0 分钟（含工具等待，粗口径）
  turn28 step32: 2.1 min / step26: 1.1 min / step20: 1.1 min / step30: 1.0 min / step31: 1.0 min
```


---

## 6. 追加：出问题时到底用的哪套配置（配置追溯）

> 2026-09-15 补充。起因：压缩耗时异常，而配置在此期间被多次修改，需要确认"当时生效的到底是哪一套"。

### 6.1 生效规则（DSH 机制，来自 dsh-agent-presets README）

| 变更方式 | 生效范围 |
|---|---|
| **进程重启**（`systemctl restart dsh-web`） | **所有会话**重新加入 generation → 全部改用重启时刻的 `agent.cordis.yml` |
| **进程内改文件** | 只有**新会话**用新配置；已加入旧 generation 的会话保持原配置（"sessions already joined keep the generation they run on"） |

**结论：光改文件不重启，正在跑的会话不会变。**

### 6.2 本次时间线

| 时刻 | 事件 | 生效的压缩相关配置 |
|---|---|---|
| 09-03 12:08 | 我修改 preset：加 `modelPolicies`（16k/32k/64k 档 → 用 **qwen3.8:27b-128k** 总结）+ `retainRatio 0.1` + `retries 2`，并重启 dsh-web | **所有会话**：128K 总结策略 |
| 09-03 ~ 09-14 | 期间多次压缩 6-19 分钟 | 同上（128K 总结） |
| **09-15 11:39:06** | 我重启 dsh-web（当时文件**仍含** 128K 策略） | **所有会话**：仍是 128K 总结 |
| 09-15 11:49 | 我**回退文件**（删除 modelPolicies，回到"压缩用原模型"） | ⚠️ **运行中的会话不变**（未重启）；仅新会话生效 |
| **09-15 14:46:51** | QW 会话又一次压缩（摘要 3,169 tokens）→ 仍慢 | **旧配置（128K 总结）** ← 文件回退对它无效 |
| 09-15 14:59:27 | 我改 `tool-jobs`（`maxWaitTimeoutMs: 60000`），文件再次变动 | 新会话 generation 更新；运行中会话仍不变 |

### 6.3 出问题时的确切配置

**发生 6-19 分钟压缩（含 09-15 14:46 那次）时，实际生效的是：**

```yaml
compaction-basic:
  modelPolicies:
    ollama/qwen3.8:27b-16k → 总结用 ollama/qwen3.8:27b-128k
    ollama/qwen3.8:27b-32k → 总结用 ollama/qwen3.8:27b-128k
    ollama/qwen3.8:27b-64k → 总结用 ollama/qwen3.8:27b-128k   ← 64K 会话走这条
  retainRatio: 0.1
  compactionRetries: 2
tool-result-pruner:
  thresholdChars: 8192 / headChars: 4096 / tailChars: 1024
```

即：**64K 会话在压缩时切换到 128K 变体做总结**（卸载/加载 20GB 模型 + 128K attention 开销），而实测压缩输入只有 **39K–53K tokens**——**原模型（64K）完全装得下，这个切换毫无必要**。这是 6-19 分钟的根因。

### 6.4 当前状态

| 层 | 内容 |
|---|---|
| **磁盘文件** | `compaction-basic` **无 config**（压缩用原模型，即路由模型自己总结）；`pruner` 8192/4096/1024；`tool-jobs.maxWaitTimeoutMs: 60000` |
| **运行中的进程**（09-15 11:39 启动） | 仍是旧 generation：**128K 总结策略**（因此现存的 QW 会话下次压缩仍会慢） |
| **要拿到新配置** | ① 开**新会话**（立即用新配置，不影响任何现有会话）；或 ② 重启 dsh-web（所有会话切新配置，但会中断正在运行的 turn） |

### 6.5 预期收益（新配置，基于实测 46 tok/s）

```
压缩输入 46K tokens（prefill ≈ 20-25s）
+ 摘要生成 3.2-7.4K tokens ÷ 46 tok/s ≈ 70-160s
= 单次压缩 1.5-3 分钟（原 6-19 分钟）
```


---

## 7. 全生命周期归因 + 机器可读接口（2026-09-18 补充）

### 7.1 全生命周期数据（QW 会话，截至 09-18）

用 `/api/session/781207bb` 全量统计：

| 指标 | 值 |
|---|---|
| **压缩次数 / 累计耗时** | **29 次 / 138 分钟** ← 第一耗时源 |
| 工具调用 / 累计耗时 | 373+ 次 / 89 分钟 |
| 生成速度中位 | 46.9 tok/s（min 0.6 / max 1355） |
| TTFT 中位 | 2.5 s |
| **TTFT 最大** | **631 s（10.5 分钟）** |

### 7.2 TTFT 异常排查结论

全生命周期 TTFT > 60s 的 step **仅 2 个**（占 0.5%）：09-02 12:39（631s）、09-02 14:45（520s）。
- **都不在压缩期间**
- 均为 **09-02 早期**，此前无后续复现（之后 TTFT ≤ 33s）
- 结论：**模型冷加载**（27B 首次加载 / keep-alive 过期后重新加载 20GB 权重）——非运行期常态，也非压缩导致

即：运行期的耗时结构是 **压缩（138 min）> 工具（89 min）> 生成**，TTFT 不是瓶颈。

### 7.3 机器可读接口（看板服务，端口 45999）

给人看的：`http://127.0.0.1:45999/`（HTML，4 秒自刷新）

给机器/AG 读的：

| 端点 | 返回 | 典型用法 |
|---|---|---|
| `GET /api` | 所有会话摘要 JSON | 总览 |
| `GET /api/session/<id前缀>` | **单会话全量明细**：`summary` + `steps[]`(每步 tokens/TTFT/生成秒/tok每s) + `tools[]`(每次工具+耗时+参数预览) + `compactions[]`(每次压缩耗时/tokens/摘要字符数) | AG 自我诊断、脚本归因 |
| `GET /api/all` | 前 6 个会话的全量明细 | 批量分析 |
| `GET /metrics` | Prometheus 文本指标（`dsh_session_phase_seconds{session,phase}`、`dsh_session_turn_elapsed_seconds`、`dsh_session_idle_seconds` …） | grep/告警/采集 |

**趋势快照**：服务每 30 秒把每个会话一行指标追加到
`/home/cx/dptest/.sessboard/metrics.jsonl`（字段：ts/session/status/turn/turn_elapsed_s/idle_s/input_tokens/output_tokens/tool_calls/phase_seconds/events）。
→ 可用于事后回答"什么时候开始变慢"，无需重解析会话日志。

示例：

```bash
# 当前哪个会话卡住了（idle 最久 + 状态）
curl -s http://127.0.0.1:45999/metrics | grep idle_seconds | sort -t' ' -k2 -rn | head

# 某会话的压缩历史（耗时/tokens/摘要长度）
curl -s http://127.0.0.1:45999/api/session/781207bb \
  | python3 -c "import json,sys; d=json.load(sys.stdin); [print(c) for c in d['compactions']]"

# 最近 20 步的生成速度（找异常慢的调用）
curl -s http://127.0.0.1:45999/api/session/781207bb \
  | python3 -c "import json,sys; d=json.load(sys.stdin); [print(s['turn'],s['step'],s['tok_per_s'],s['ttft_s']) for s in d['steps'][-20:]]"
```

### 7.4 当前基线（新配置，2026-09-15 15:08 重启后生效）

| 项 | 期望值 | 实测 |
|---|---|---|
| 单次压缩 | 1.5-3 分钟 | **179s / 184s** ✅ |
| 生成速度 | 30-60 tok/s | 中位 46.9 ✅ |
| TTFT | < 30s（热模型） | 中位 2.5s ✅ |
| 单次阻塞等待上限 | 60s（`tool-jobs.maxWaitTimeoutMs`） | 待观察模型行为 |
