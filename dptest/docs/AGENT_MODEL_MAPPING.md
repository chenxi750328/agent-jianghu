# vcompany AG → 模型映射与 Fallback 策略（DSH 集成）

> 2026-09-02 定稿。依据：vcompany 全编制表 + 各 AG preset 描述中的通道标签 + 本机
> Cursor Ultra 订阅实际额度状态。**所有 Cursor 系模型须走 7890 代理**（直连被区域降级）。

## 1. 模型资源分级（当前可用性）

| 档 | 模型（Cursor id 走代理后） | 定位 | 可用性（2026-09-02） |
|---|---|---|---|
| **T0 顶配** | `claude-fable-5*`（NO ZDR） | **Anthropic 最贵旗舰**（Mythos 级，Opus 的 2 倍价） | ⚠️ Ultra 池额度耗尽，**9/8/2026 重置** |
| **T1 旗舰** | `claude-opus-5*`、`gpt-5.6-sol*`/`max` | 旗舰（Opus 为 Fable 半价） | ⚠️ 同上（同池） |
| **T2 中档** | `claude-sonnet-5*`、`gpt-5.6*` | 中档 | ⚠️ 同上（同池） |
| **T3 Cursor 通用** | `cursor-grok-4.6-high/xhigh`、`composer-2.5` | 额度内 | ✅ |
| **T4 DeepSeek** | `deepseek-v4-pro`/`flash` | 常开 | ✅ |
| **T5 本地兜底** | `qwen3.8:27b`（ollama） | 免费离线 | ✅ |
| **T2 Cursor 通用** | `cursor-grok-4.6-high/xhigh`、`composer-2.5` | ✅ 额度内（代理后） |
| **T3 DeepSeek** | `deepseek-v4-pro` / `deepseek-v4-flash`（官方） | ✅ 常开 |
| **T4 本地兜底** | `qwen3.8:27b`（ollama 11434，免费离线） | ✅ 永远可用（慢） |
| Shell 通道 | 无 LLM（命令直跑） | — |

**代理**：Cursor 相关一律 `HTTPS_PROXY=http://172.28.16.1:7890`（Windows 宿主）。
**额度**：T0/T1 同 Ultra 池，9/8 重置后恢复；重置前自动走 T2。

## 2. Fallback 链（统一策略）

```
首选（按 AG 表）
  ├─ usage limit / Cannot use → 链内下一档（T0→T1→T2→T3）
  ├─ Cursor 整体不通（Connect error / 网络 / agent error）
  │     └─> deepseek-v4-flash（T4，官方 API）
  │           └─> qwen3.8:27b（T5，本地 ollama，最终兜底）
  └─ 任务级错误（模型跑起来了但任务失败）→ 不降级，报错回编排器（AG 决策改派）
```

**分级含义**：`usage limit` = 额度问题 → 降档重试；`Connect error`/超时 = 通道问题 → 跨通道；
任务内错误（代码错/工具失败）→ 换模型无意义，回编排器。

## 3. AG 映射表（30 个 preset）

图例：`首选 / F1 / F2 / 兜底`；兜底统一 `qwen3.8:27b`（表内省略，标 `→qwen`）

> **Fable 5 定位修正**：Anthropic 2026 新一代层级 **Fable(最贵旗舰,NO ZDR) > Opus(半价旗舰) > Sonnet(中档) > Haiku**。
> 此前误将 fable 与 sonnet 同归 T1；实际 fable 是最顶配——仅最高价值任务（架构终审/总裁级决策）使用，日常旗舰用 opus。。

### 3.1 决策/治理层（重思考，T0 优先）
| preset | AG（角色） | 首选 | F1 | F2 | 兜底 |
|---|---|---|---|---|---|
| vcompany-main | 陈小二 PM/PO（编排） | claude-opus-5 | deepseek-v4-pro | grok-4.6-high | →qwen |
| vcompany-pm-po | PM+PO（IPD 编排） | claude-opus-5 | deepseek-v4-pro | grok-4.6-high | →qwen |
| vcompany-vp | 副总裁（门禁/治理） | claude-opus-5 | deepseek-v4-pro | grok-4.6-high | →qwen |
| vcompany-arch | 架构（TR1/评审） | claude-opus-5 | claude-sonnet-5 | grok-4.6-high | →qwen |
| vcompany-qa | QA/IPD 门禁核查 | claude-sonnet-5 | grok-4.6-high | deepseek-v4-flash | →qwen |

### 3.2 Sonnet/Cursor 标签（中重，T1→T2）
| preset | AG（角色） | 首选 | F1 | F2 | 兜底 |
|---|---|---|---|---|---|
| vcompany-claude-agent | 陈正孤 QA 审批（Sonnet 日限） | claude-sonnet-5 | grok-4.6-high | composer-2.5 | →qwen |
| vcompany-cursor-agent | 陈正飞 DEV 补丁（Cursor） | claude-sonnet-5 | grok-4.6-high | composer-2.5 | →qwen |
| vcompany-dev | 研发（补丁/openspec） | claude-sonnet-5 | grok-4.6-high | deepseek-v4-flash | →qwen |
| vcompany-chenfangjin | 陈方锦 跨项评审（Sonnet） | claude-sonnet-5 | grok-4.6-high | composer-2.5 | →qwen |
| vcompany-chenfangxian | 陈方弦 架构草图（Cursor/Sonnet） | claude-sonnet-5 | grok-4.6-high | composer-2.5 | →qwen |
| vcompany-chenfangzhu | 陈方筑 构建 CI（Shell/Cursor） | grok-4.6-high | composer-2.5 | deepseek-v4-flash | →qwen |
| vcompany-chenzhengchang | 陈正长 文档段落（Cursor） | grok-4.6-high | composer-2.5 | deepseek-v4-flash | →qwen |
| vcompany-chenzhenggong | 陈正共 类脑 M0（Sonnet） | claude-sonnet-5 | grok-4.6-high | deepseek-v4-flash | →qwen |
| vcompany-chenzhengshui | 陈正水 Workflow 字段（Cursor fast） | grok-4.6-high | composer-2.5 | deepseek-v4-flash | →qwen |
| vcompany-chenzhengxia | 陈正霞 Tiger 风险（Sonnet） | claude-sonnet-5 | grok-4.6-high | deepseek-v4-flash | →qwen |

### 3.3 DeepSeek 标签（中轻，T3 首选）
| preset | AG（角色） | 首选 | F1 | F2 | 兜底 |
|---|---|---|---|---|---|
| vcompany-syseng | 系统工程师（CI/提交） | deepseek-v4-pro | grok-4.6-high | composer-2.5 | →qwen |
| vcompany-chenfangduan | 陈方端 需求条目 | deepseek-v4-pro | claude-sonnet-5 | grok-4.6-high | →qwen |
| vcompany-chenfangsi | 陈方思 系统约束 | deepseek-v4-pro | grok-4.6-high | composer-2.5 | →qwen |
| vcompany-chenfangse | 陈方瑟 QA 检查项 | deepseek-v4-flash | grok-4.6-medium | composer-2.5 | →qwen |
| vcompany-chenxiaoqi | 陈小七 CCB 纪要 | deepseek-v4-flash | grok-4.6-medium | composer-2.5 | →qwen |
| vcompany-chenzhengluo | 陈正落 PL 里程碑 | deepseek-v4-pro | grok-4.6-high | composer-2.5 | →qwen |
| vcompany-chenzhengyi | 陈正一 指标说明 | deepseek-v4-flash | grok-4.6-medium | composer-2.5 | →qwen |

### 3.4 Ollama/本地域（T4 为主，chenxiaojiu 的领域）
| preset | AG（角色） | 首选 | F1 | F2 | 兜底 |
|---|---|---|---|---|---|
| **vcompany-chenxiaojiu** | **陈小九 本地模型/推理（INF-03）** | **deepseek-v4-flash** | **qwen3.8:27b** | grok-4.6-medium | →qwen |
| vcompany-qwen | 陈正色 推广文案（Dashscope） | qwen3.8:27b | deepseek-v4-flash | grok-4.6-medium | →qwen |
| vcompany-llama-agent | 陈正齐 测试用例（Codex/Ollama） | codex(gpt-5.3) | grok-4.6-medium | qwen3.8:27b | →qwen |

### 3.5 MKT/Gemini 与 Shell 纪律
| preset | AG（角色） | 首选 | F1 | F2 | 兜底 |
|---|---|---|---|---|---|
| vcompany-gemini | 陈方无 市场洞察（Gemini 订阅优先） | gemini-3.7-flash | grok-4.6-medium | deepseek-v4-flash | →qwen |
| vcompany-chenzhengqiu | 陈正秋 infra 探针（**仅 Shell，禁 Sonnet**） | Shell 直跑 | — | — | — |
| vcompany-chenzhengqiu-flash | 陈正秋-FLASH（Shell/Flash） | Shell 直跑 | deepseek-v4-flash | — | — |
| vcompany-chenzhengtian | 陈正天 巡检摘要（Shell） | Shell 直跑 | deepseek-v4-flash | grok-4.6-medium | →qwen |
| vcompany-chenzhengyu | 陈正与 Tiger 数据探针（Ollama） | qwen3.8:27b | deepseek-v4-flash | — | →qwen |

## 4. 落地状态与建议

| 层 | 现状 | 建议 |
|---|---|---|
| 主会话 `agent-default-model` | cursor-bridge/grok-4.6-high（单一，无链） | 保持 T2 稳定默认；AG 要 T0/T1 按映射手动切（9/8 后） |
| subagent `cursor` provider（cursor-provider.js v2） | cursor 内链：grok→composer→grok-medium（额度内安全） | 已支持 `CURSOR_SUBAGENT_MODELS` 前置 claude；**跨通道兜底（→ollama）下一步做** |
| subagent `spawn`（deepseek） | 主模型直派 | 即 T3 通道 |
| 本地 ollama | `qwen3.8:27b` provider 已注册 | T4 最终兜底（离线可用） |

**待办**：cursor-provider 插件扩展跨通道 fallback（cursor 全败 → 直调 ollama qwen）——按用户决策本轮只出文档，代码下轮做。

## 5. 运维要点
- 额度周期：T0/T1 Ultra 池 **每月 9 日前后重置**（本次 9/8）；重置前映射自动落 T2
- 代理：Cursor 相关请求必须走 7890（区域降级）；已固化在 cursor-agent.sh + systemd services
- 验证 fallback：`CURSOR_SUBAGENT_MODELS='claude-opus-5-thinking-high,cursor-grok-4.6-high'` 重启 dsh-web 后派任务，观察先撞 usage limit 再自动降 grok

## 6. 降级判断依据：错误分类 → 重试/降级决策矩阵（2026-09-02）

**核心原则**：
- **重试** = 错误可能是**瞬时**的（网络抖动/服务端 internal/限流）→ 重试同一模型，避免浪费高级额度
- **降级** = 错误是**确定性**的（额度/权限/模型不可用）→ 重试无意义，换下一档
- **绝不自动重试已开始的任务**：Cursor agent 有副作用（写文件/改代码），重试=**重复执行**。

| # | 错误信号（实测来源） | 分类 | 动作 |
|---|---|---|---|
| 1 | `usage limit ... reset`（Ultra 额度满） | 确定性-额度 | **降级**下一档（不重试） |
| 2 | `Cannot use this model` / Bedrock disabled | 确定性-权限/模型 | **降级**（不重试） |
| 3 | `Connect error internal` / `resource_exhausted` | 服务端瞬时（实测冷却 30-60s 自愈） | **退避重试** ×3（2s/8s/20s）→ 耗尽降级 |
| 4 | 5xx / HTTP 错误 | 服务端瞬时 | 同上重试 → 耗尽降级 |
| 5 | **首 token 前**超时/无任何输出 | 服务端/网络未开始 | 安全重试 ×2 → 降级（任务未开始，无副作用） |
| 6 | **已开始**（有输出/工具事件）后停顿 | 长任务在跑（实测 agent 任务 30s-5min 正常） | **等待**，不重试；心跳超阈值才报告编排器 |
| 7 | 任务完成但 `is_error=true`（工具失败等） | 任务级失败 | **不降级**（换模型一样错），报回编排器决策 |
| 8 | spawn/网络层失败 | 通道问题 | 跨通道：deepseek → qwen（本地） |

### 重试 vs 降级的判定逻辑（伪代码）
```
attempt(model):
  r = run(model)
  if r 成功: return r
  cls = classify(r.error)          # 按上表 1-8
  if cls == 确定性:  降级下一档(model)         # 不重试
  if cls == 瞬时:    for i in 1..3: 退避重试; 仍败 → 降级下一档(model)
  if cls == 未开始超时: 重试 2 次 → 降级
  if cls == 执行中停顿: 继续等待(心跳) → 超长报告
  if cls == 任务失败:  抛回编排器(不降级)
```

### 为什么"任务时间长"绝不自动降级
Cursor agent 任务有真实副作用。降级/重试会**同一任务跑两遍**（例如补丁打两次、文件写两遍）。
- 时间长的正确动作：**等**（无总超时，靠 abort/心跳）
- 只有**确认任务未开始**（无任何输出）时的超时才安全重试
- 中断/超长的任务 → 报"状态未知，可能部分执行" → 编排器（AG）决策：幂等任务可重试，否则检查现场

### 当前实现差距（cursor-provider.js v2）
| 能力 | 现状 | 需补 |
|---|---|---|
| 确定性错误降级（usage limit / cannot use） | ✅ 已实现 | — |
| 瞬时错误退避重试 | ❌ 直接抛 | 补分类+重试（矩阵 #3/#4） |
| 未开始超时安全重试 | ❌ 无超时检测 | 补首 token 超时检测 |
| 执行中停顿等待 | ✅ 无总超时（天然等待） | 补心跳报告 |
| 跨通道 fallback → ollama | ❌ | 下轮扩展 |

## 7. 成本-频度-职责 三维决策（2026-09-02 补充）

### 维度定义
| 维度 | 档位 | 判据 |
|---|---|---|
| **职责质量敏感度 S** | S-高：决策/架构/审批/终审（一次成型，错成本大）<br>S-中：开发/补丁/评审/需求（要质量，可迭代）<br>S-低：例行/探针/纪要/巡检/文案（模板化） | 任务性质 |
| **调用频度 F**（outbox 实测近似） | F-高：流水线例行（如陈小六 822 条）<br>F-中：按需任务（陈正飞 22、评审类）<br>F-低：决策/审批/里程碑点 | outbox/任务量 |
| **成本档 C** | C1 Ultra 池（fable/opus/sonnet/gpt 共享，**9/8 重置稀缺**）<br>C2 grok/composer（额度内，月度有限）<br>C3 deepseek API（按量，慎用）<br>C4 qwen 本地（免费，慢） | 池/计费 |

### 决策规则（成本-质量最优，不是角色最优）
```
S-高 × F-低  → fable/opus     （好钢刀刃：架构终审/VP/门禁，一天几次）
S-中 × F-中  → sonnet/grok-high（开发/评审主力；池尽自动 grok）
S-低 × F-高  → qwen 本地 / grok-medium（例行流水线别碰池子，陈小六 822 条走免费）
S-低 × F-低  → grok-medium / composer
任何 S × F 的 Cursor 通道不可用 → deepseek → qwen（T4/T5 链）
```

### 主要 AG 三维行（频度取自 outbox 实测，2026-09-02）
| preset | S | F(量) | 推荐主链（成本感知） | 策略 |
|---|---|---|---|---|
| vcompany-main / pm-po / vp | 高 | 低 | fable-5 → opus-5 → grok-high | 决策点，频度低，可烧 C1 |
| vcompany-arch / qa(门禁) | 高 | 低-中 | opus-5 → sonnet-5 → grok-high | 评审低频高价值 |
| vcompany-claude-agent(审批) | 高 | 中 | sonnet-5 → grok-high | 审批量大时降 sonnet 省池 |
| vcompany-cursor-agent / dev | 中 | 中(22) | sonnet-5 → grok-high → composer | 开发主力，池尽降 grok |
| vcompany-chenfangxian(草图) | 中 | 低 | sonnet-5 → grok-high | — |
| vcompany-syseng(CI/提交) | 中 | 中 | deepseek-pro → grok-high | C3 常开保底 |
| vcompany-llama-agent(测试) | 中-低 | 高(12) | grok-medium → qwen | 测试探针别烧池 |
| vcompany-chenfangduan/fangsi(需求/约束) | 中 | 中-低 | deepseek-pro → grok-high | 文档型，C3 划算 |
| **chenxiaojiu（本地域）** | 中 | 中 | deepseek-flash → qwen → grok-medium | 本来就管本地模型 |
| vcompany-qwen(文案) | 低 | 高 | qwen → deepseek-flash | 免费优先 |
| vcompany-gemini(MKT) | 低-中 | 中 | gemini-3.7 → grok-medium | Gemini 订阅优先（另计） |
| vcompany-chenzhengqiu(探针) | 低 | 高 | **Shell 直跑** | 禁模型 |
| vcompany-chenzhengqi / chenzhengfei 批量流 | 低 | 高 | grok-medium → qwen | 高频例行 |

### 池子预算策略（Ultra 池 9/8 重置，月内有限）
1. **重置前（现在）**：T0/T1/T2 全池尽 → 实际自动走 grok（T3）——映射表高优模型是"池恢复后"目标
2. **池恢复后**：C1 只给 S-高×F-低；S-中主力 sonnet/grok；S-低一律不碰池
3. **省池铁律**：F-高的例行 AG 永久锁 qwen/grok-medium（哪怕池有额度）——822 条×opus 会把池一天烧干
