# vcompany AG → 模型映射与 Fallback 策略（DSH 集成）

> 2026-09-02 定稿。依据：vcompany 全编制表 + 各 AG preset 描述中的通道标签 + 本机
> Cursor Ultra 订阅实际额度状态。**所有 Cursor 系模型须走 7890 代理**（直连被区域降级）。

## 1. 模型资源分级（当前可用性）

| 档 | 模型（Cursor id 走代理后） | 可用性（2026-09-02） |
|---|---|---|
| **T0 重思考** | `claude-opus-5*`、`gpt-5.6-sol*` | ⚠️ Ultra API 额度本月耗尽，**9/8/2026 重置** |
| **T1 中档** | `claude-sonnet-5*`、`claude-fable-5*`、`gpt-5.6*` | ⚠️ 同上（同池额度） |
| **T2 Cursor 通用** | `cursor-grok-4.6-high/xhigh`、`composer-2.5` | ✅ 额度内（代理后） |
| **T3 DeepSeek** | `deepseek-v4-pro` / `deepseek-v4-flash`（官方） | ✅ 常开 |
| **T4 本地兜底** | `qwen3.8:27b`（ollama 11434，免费离线） | ✅ 永远可用（慢） |
| Shell 通道 | 无 LLM（命令直跑） | — |

**代理**：Cursor 相关一律 `HTTPS_PROXY=http://172.28.16.1:7890`（Windows 宿主）。
**额度**：T0/T1 同 Ultra 池，9/8 重置后恢复；重置前自动走 T2。

## 2. Fallback 链（统一策略）

```
首选（按 AG 表）
  ├─ usage limit / Cannot use → 链内下一档（T0→T1→T2）
  ├─ Cursor 整体不通（Connect error / 网络 / agent error）
  │     └─> deepseek-v4-flash（T3，官方 API）
  │           └─> qwen3.8:27b（T4，本地 ollama，最终兜底）
  └─ 任务级错误（模型跑起来了但任务失败）→ 不降级，报错回编排器（AG 决策改派）
```

**分级含义**：`usage limit` = 额度问题 → 降档重试；`Connect error`/超时 = 通道问题 → 跨通道；
任务内错误（代码错/工具失败）→ 换模型无意义，回编排器。

## 3. AG 映射表（30 个 preset）

图例：`首选 / F1 / F2 / 兜底`；兜底统一 `qwen3.8:27b`（表内省略，标 `→qwen`）。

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
