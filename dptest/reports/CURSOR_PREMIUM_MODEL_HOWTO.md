# Cursor CLI 高级模型正确用法（给 QW / 各 AG 的速查）

> 作者：陈小九（DP 侧）· 2026-09-18
> 目的：QW 会话反复卡在"高级模型跑不通"，本文给出**已验证可用的正确姿势**与错误对照表。
> 关键前提：**Ultra 额度已于 09-08 重置** —— 旗舰模型现在实际可用（下方有实测证据）。

---

## 0. 一句话结论

**走 7890 代理 + 用 `cursor-agent models` 输出的准确 id** —— 两者缺一不可。
实测：`claude-opus-5-thinking-high` **6.2 秒返回成功**；而 QW 用的 `claude-opus-4-8` 直接报
`Cannot use this model`（该 id 不在白名单里）。

---

## 1. 三条铁律

### 铁律 1：必须走 7890 代理（否则模型列表被降级）

Cursor 服务端按**出口区域**下发模型清单：直连（国内 IP）只给 23 个降级模型
（grok / composer / kimi / glm），**没有 claude / gpt / gemini**；走代理才有完整 222 个。

```bash
# 正确写法（WSL 里代理在 Windows 宿主，不是 127.0.0.1！）
export HTTPS_PROXY=http://172.28.16.1:7890
export HTTP_PROXY=http://172.28.16.1:7890
export NODE_USE_ENV_PROXY=1          # ← node 的 fetch 默认不读 *_PROXY，必须加这个
```

> **用 `/home/cx/dptest/cursor-agent.sh` 就不用自己设**：该包装脚本已内置代理自动探测
> （优先 `172.28.16.1:7890`，回退 `127.0.0.1:7890`）。

### 铁律 2：模型 id 必须来自 `cursor-agent models` 的实际输出

**白名单校验是精确匹配**——猜名字一定失败。已验证的坑：

| 尝试的 id | 结果 | 原因 |
|---|---|---|
| `claude-opus-4-8` | ❌ `Cannot use this model` | 不在清单里（清单是 `claude-opus-5-*` 等变体形式） |
| `claude-opus-5-thinking-high` | ✅ 成功（6.2s） | 清单里的准确 id |
| `gpt-5` | ❌ | 清单里是 `gpt-5.6-sol-high` / `gpt-5.3-codex` 等 |
| `opus` / `sonnet`（裸别名） | ❌ | 不支持裸别名 |

> ⚠️ `--help` 文本里的 `'claude-opus-4-8[context=1m,effort=high,fast=false]'` 只是**参数化语法示例**
> （教你怎么写 `[k=v]` 覆盖），**不是可用模型 id**。别照抄。

**先查再调**（每次开工第一件事）：
```bash
cd /home/cx/dptest && ./cursor-agent.sh models | head -40
```

### 铁律 3：额度分池，报错要分清

| 报错 | 含义 | 处理 |
|---|---|---|
| `Cannot use this model: X` | id 错，或代理没生效（清单降级） | 查 id / 检查代理 |
| `usage limit ... reset <date>` | 该池额度用完（**09-08 已重置**） | 等重置或换模型 |
| `Connect error internal` / `resource_exhausted` | 服务端瞬时限流 | 退避重试（冷却 30-60s 自愈） |

**当前额度状态（2026-09-18 实测）**：`claude-opus-5-thinking-high` ✅ 可用。

---

## 2. 可用高级模型 id（走代理后的准确清单节选）

```
# 旗舰
claude-opus-5-thinking-high          Claude Opus 5 1M Thinking     ← 实测 ✅ 6.2s
claude-opus-5-thinking-xhigh         Claude Opus 5 1M Extra High Thinking
claude-opus-5-high / -medium / -low  各档（不带 thinking 的版本）
claude-opus-5-thinking-max           最高档
claude-opus-4-8-high / -xhigh / -max Opus 4.8 系（注意：**必须带档位后缀**）

# 中档
claude-sonnet-5-thinking-high        Claude Sonnet 5 1M Thinking
claude-sonnet-5-thinking-xhigh
claude-fable-5-thinking-high         Fable 5（最贵旗舰，慎用）
claude-fable-5-thinking-xhigh

# GPT 系
gpt-5.6-sol-high                     GPT-5.6 Sol 1M High
gpt-5.6-sol-xhigh
gpt-5.6-luna-high                    GPT-5.6 Luna 1M High
gpt-5.2
gpt-5.3-codex / -high / -xhigh        Codex 5.3（codex 专用线）

# Gemini
gemini-3.7-flash-high                Gemini 3.7 Flash

# 额度内通用（代理与否都可用的降级池）
cursor-grok-4.6-high / -xhigh
composer-2.5
kimi-k3-high / kimi-k3-max
glm-5.2-high / glm-5.2-max
```

完整 222 个：`./cursor-agent.sh models`

---

## 3. 调用模板（复制即用）

```bash
cd /home/cx/dptest

# ① 前台、看结果（短任务）
CURSOR_NO_FORCE=1 timeout 180 ./cursor-agent.sh -p \
  --output-format stream-json \
  --model claude-opus-5-thinking-high \
  "你的任务描述" 2>&1 | tail -5

# ② 后台、避免工具 60s 等待帽（长任务推荐）
nohup bash -c 'cd /home/cx/dptest && CURSOR_NO_FORCE=1 ./cursor-agent.sh -p \
  --output-format text --model claude-opus-5-thinking-high "长任务..." \
  > /tmp/opus-run.out 2>&1' &
# 然后用 job_output / 读文件取结果（**别用 wait:true 干等**，DSH 完成时会通知）
```

要点：
- `--print`（`-p`）非交互；`--trust` 已由包装脚本带上
- 长任务**后台跑**，不要 `job_output(wait:true, timeout_ms:900000)` 阻塞主会话
  （DSH 单次阻塞帽默认 10 分钟，本机 preset 已收紧到 **60 秒**）
- 需要只读分析时加 `--mode ask`（禁写/禁 shell 破坏性操作）
- 需要 JSON 结构化结果：`--output-format json`（结果在最后一行 `.result`）

---

## 4. 快速自检（跑不通时按顺序做）

```bash
# 1) 代理通不通（应返回 HTTP 2xx/3xx）
curl -s -o /dev/null -w "via-proxy HTTP=%{http_code}\n" -m 10 \
  -x http://172.28.16.1:7890 https://cursor.com

# 2) 模型清单是否完整（数一下，完整应 200+；只有 20 多个=代理没生效）
cd /home/cx/dptest && ./cursor-agent.sh models | grep -cE "^- "

# 3) 清单里有没有你要的 id（精确匹配）
./cursor-agent.sh models | grep -F "claude-opus-5-thinking-high"

# 4) 最小调用验证
./cursor-agent.sh -p --output-format stream-json \
  --model claude-opus-5-thinking-high "Reply with exactly: OK" 2>&1 | tail -2
```

若第 2 步只有 20 多个模型 → **代理没生效**：检查 `HTTPS_PROXY` 是否指向
`172.28.16.1:7890`（不是 127.0.0.1），以及是否设了 `NODE_USE_ENV_PROXY=1`。

---

## 5. 通过 DSH provider 直接用（省去自己拼命令行）

DSH 的模型选择器里已有这些通道（`~/.dsh/settings.yaml` 注册）：

| provider 显示名 | 端口 | 特点 |
|---|---|---|
| **Cursor SDK（官方通道）** | 45202 | 官方 @cursor/sdk，tool_calls 透传，含 claude/gpt/gemini 条目 |
| Cursor 模型层桥 | 45201 | 逆向桥，含 glm/kimi |
| Cursor CLI | 45200 | CLI 黑盒（自执行工具，无 tool_calls） |

⚠️ 走 provider 时**同样依赖代理**（45202 的 systemd 服务已注入代理 env）。

---

## 6. 附：本机已知的有效事实（2026-09-18）

- 代理地址：**172.28.16.1:7890**（Windows 宿主；`127.0.0.1:7890` 在 WSL 里不通）
- `cursor-agent` 版本：2026.08.31-4057e58（`~/.local/bin/cursor-agent`）
- 包装脚本：`/home/cx/dptest/cursor-agent.sh`（自动代理 + key 注入 + HOME 重定向）
- 实测：`claude-opus-5-thinking-high` → `OPUS-WORKS`，6.2s，`is_error:false` ✅


---

## 7. 凭据与登录：别折腾 login（QW 曾在此绕了三轮）

### 7.1 三套凭据并存（这是困惑的源头）

| 通道 | 位置 | 内容 | 谁在用 |
|---|---|---|---|
| **包装脚本** | `/home/cx/dptest/.cursorcfg/cursor/auth.json` | accessToken + refreshToken + **apiKey** | `./cursor-agent.sh`（内部把 `XDG_CONFIG_HOME` 重定向到工作区内） |
| **真实 HOME** | `/home/cx/.config/cursor/auth.json` | accessToken + refreshToken | **直接调** `cursor-agent`（不经过包装脚本）时 |
| **API key（本地池）** | `/home/cx/dptest/.cursor-api-key` | `crsr_...` | 本地池通道（只有 grok/composer/kimi/glm/cursor-small） |

账号：`chenxi0328@gmail.com`（Ultra）｜`cursor-agent status` → `✓ Logged in`

### 7.2 为什么"看起来像 token 过期"

**直连（不走 7890 代理）时**，`cursor-agent models` 会报：
```
Authentication failed: your Cursor credentials or API key are invalid or expired
```
→ 极易误判为"token 过期"，于是去重新 login（QW 就绕了 19→19b→19c 三轮）。

**真相**：那是**直连被区域限制**的表现，不是 token 过期。
- ✅ 正确做法：**设代理 + `NODE_USE_ENV_PROXY=1`** → 同一把 token 立刻正常（实测：`claude-opus-5-thinking-high` 走代理 6.2s / 26s 成功）
- ❌ 反模式：看到 "invalid or expired" 就去 `cursor-agent login` / 翻 auth 存储 —— 会白折腾，还可能把两套 auth.json 搞乱

### 7.3 判断顺序（跑不通时）

```
1) 代理设了吗？（HTTPS_PROXY=http://172.28.16.1:7890 + NODE_USE_ENV_PROXY=1）
   └ 没设 → 先设，别动登录
2) ./cursor-agent.sh models | grep -cE "^- "   → 200+ 说明代理生效；20+ 说明没生效
3) 模型 id 是否精确命中清单？（§1 铁律 2）
4) 三步都对还失败 → 才是真异常：查 status / 退避重试（§1 铁律 3）
```

**一句话**：`invalid or expired` ≠ 该重新登录，**先怀疑代理**。


---

## 8. 代理隧道抖动实测：会断，但能恢复（2026-09-22 对照实验）

> 起因：QW 反馈「7890 代理对 Cursor api5 后端这条隧道，短查询能过、生成中途必掉」。
> 本节以一次**受控长任务实验**判定该说法。

### 8.1 实验设计

```
命令：./cursor-agent.sh -p --output-format stream-json --stream-partial-output
      --model claude-opus-5-thinking-high
      "写约 250 行中文技术文档…用 write 工具写到 /tmp/opus-long-out.md，完成后回复 DONE 和行数"
代理：HTTPS_PROXY=http://172.28.16.1:7890（+ NODE_USE_ENV_PROXY=1）
判据：① 是否出现流中断（retry 事件）② 中断发生的时间点 ③ 最终是否成功产出
```

### 8.2 结果

| 指标 | 实测 |
|---|---|
| **最终结果** | ✅ `EXIT=0`、`"subtype":"success"`、`is_error:false` |
| 耗时 | 296 s（约 4.9 分钟） |
| **产出** | `/tmp/opus-long-out.md` **252 行**（目标 250）✅ 内容完整（含标题/引言/各章节） |
| **流中断** | **2 次**：`{"type":"retry","subtype":"starting","attempt":1 / 2,"is_resume":false}` |

**中断时间分布（关键）**：

```
10:41:38  启动
~10:42:03 retry attempt=1     ← 启动后约 25 秒（建连/预热阶段）
~10:43:01 retry attempt=2     ← 约 57 秒
之后 ≈ 4 分钟全程无 retry    → 成功完成
```

### 8.3 判定

| 说法 | 判定 | 依据 |
|---|---|---|
| 「短查询能过」 | ✅ 成立 | 6.2 s 短任务成功（§6） |
| 「生成**中途必掉**」 | ⚠️ **半成立** | 确实断 2 次；但**不是必失败**——CLI 自带 retry 兜住，最终 `EXIT=0`、252 行产出 |
| 隐含「长任务跑不了 / 死窗口」 | ❌ **不成立** | 5 分钟长任务跑完并交付 |
| 早期假说「长静默段被服务端回收（H3）」 | ❌ **被否证** | 中断集中在**前 1 分钟建连期**；之后 4 分钟连续生成零中断 |

**修正后的机制描述**：代理隧道对 `api5/agentn` 家族的**早期建连/预热阶段**较易抖动（首分钟 1-2 次重试），**握手稳定后长生成可连续通过**。这与"长任务必被掐"相反。

### 8.4 实践建议（写进纪律）

1. **长任务预期"会重试 1–2 次、总耗时 +1–2 分钟"**——属正常，不要据此判定故障
2. **真失败判据**：日志出现 `Connection lost to agentn.global.api5.cursor.sh` / `RetriableError` **且 retry 耗尽仍无 `success`** → 才是失败，此时换通道
3. **绝不可因抖动而放弃代理**：直连是**确定失败**（模型清单降级到 23 个，claude/gpt 直接 `Cannot use this model`）；代理是**可能抖动但可完成**
4. **兜底顺序**：opus/sonnet 走代理（容忍抖动）→ 真失败则降级 `cursor-grok-4.6-xhigh`（直连自研池，稳定，T-04 已验证 241L 长稿成功）
5. 抓流一律带 `--output-format stream-json --stream-partial-output`：`retry` 事件可观测，便于区分"抖动重试"与"真失败"


---

## 9. Cursor CLI 后端（45200）三处修复（2026-09-29）

> 起因：实测发现「模型层桥（45201）可用，而 CLI 后端（45200）回复语无伦次」。
> 定位后确认**不是 cursor CLI 本身的问题**，而是自写网关（cursor-gateway.js）的 3 个缺陷。

### 9.1 【核心】超长 prompt 撞 Linux argv 上限 → 回复语无伦次

```
现象：CSR 会话（143K tokens 历史）回复重复、断裂、逻辑混乱
实测：143K tokens → 渲染 ≈ 357K 字符 ≈ 1MB 文本
      Linux 单参数上限 MAX_ARG_STRLEN = 128 KiB
      → spawn 报 "Argument list too long"，或参数被截断 → cursor 收到残缺输入
对照：45201 桥走 HTTP POST body（无 argv 限制）→ 一直正常 ✅
```

**修复**：prompt 超过 40K 字符时写入工作区文件，参数改为短句引用：
```
文件：<workspace>/.cursor-gw/p-<ts>-<rand>.txt（保留最近 20 个）
参数："请先用 Read 工具完整读取文件 <path>（含完整任务与上下文），然后严格按其中要求执行"
```
（顺带实测：**cursor-agent 不读 stdin**——`echo x | cursor-agent -p "读stdin里的标记"` 回"未收到任何标准输入内容"，所以只能用文件方案。）

**验证**：628KB（642,328 字符）prompt → `http:200`、49.4s、任务正确完成 ✅

### 9.2 每轮 cold → warm 命中（会话 key 不匹配）

```
问题：DSH 每轮把「运行时上下文」当 user 消息注入（file policy / approval policy / 工具快照…），
      文本每轮都变（实测 456 → 15,813 → 24,936 字符，hash 三种）
      旧 key = sha1(model + system + 【首条 user】) → 首条常是这条注入 → 每轮变 → 全 cold
      → 每轮重发全量历史（40-143K tokens）→ 单轮 2-4 分钟
```

**修复**：多级 key（最具体优先，逐级尝试；命中后把 chatId 登记到所有候选 key）：
```
候选1 = sha1(model + system + 真实user#1 + 真实user#2)
候选2 = sha1(model + system + 真实user#1)
"真实 user" = 非注入（长度 ≤1500 且不以 "Current runtime context"/"#"/"<timestamp>" 开头）
```
**验证**：同会话多轮 51.5s（cold）→ **14.6s（warm=true，只发增量）** ✅

### 9.3 【教训】system-only key 导致跨会话串台

第一版修复用了"最宽松候选 = sha1(model + system)"，结果：
```
两个不相关会话共用同一句短 system → 撞同一 key
→ 第二次请求 resume 了第一次的 Cursor 会话
→ 问"总结我们聊了什么"（58K 历史）却回答"你让我记住数字 4242"（另一会话内容）
```
**修复**：**移除 system-only 候选**——每个 key 必须含真实对话内容（≥1 条真实 user）。
**验证**：会话B 回复"苹果"，未串到会话A 的"7777"或旧会话的"4242" ✅

### 9.4 当前状态与选型建议

| 后端 | 端口 | 状态 | 适合 |
|---|---|---|---|
| **Cursor SDK（官方）** | 45202 | ✅ tool_calls 透传、188 模型 | **首选**（编排/工具调用） |
| **模型层桥** | 45201 | ✅ 可用（HTTP body 无长度限制） | tool_calls 场景备选 |
| **Cursor CLI** | 45200 | ✅ 三处修复后可用（长历史走文件、warm 命中、不串台） | 派活式使用；多轮会话已可用 |

**通用纪律**（与 §8 一致）：
- 长任务**后台跑**，别 `job_output(wait:true)` 干等（本机 preset 单次等待上限已收紧到 60s）
- 前沿模型（claude/gpt/gemini）**必走 7890 代理**；自研池（grok/composer）直连即可
- 断线重试 1-2 次属正常（§8.4），retry 耗尽无 success 才判定真失败
