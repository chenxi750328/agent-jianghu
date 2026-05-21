# AG角色体系终极规划
> 版本 v3.0 | 2026-05-21 | 基于12维度全业务矩阵+benchmark评估

## 一、12维度→AG映射（含评审机制+成本）
| # | 维度 | 执行AG | 执行后端 | 月Token | 评审AG | 评审方式 | 评审后端 |
|---|------|--------|---------|---------|--------|---------|---------|
| 1 | 行业洞察 | 陈方无(chenfangwu) | gemini 2.5-flash | ~2M | 陈正孤 | 1v1 | sonnet |
| 2 | 产品需求 | 陈正落(chenzhengluo) | deepseek-v4-pro | ~5M | 陈正孤 | 1v1 | sonnet |
| 3 | 架构设计 | 陈正长(chenzhengchang) | cursor-local | Cursor订阅 | 陈正孤+陈方锦 | 讨论(陈正长+陈正孤+陈方锦,2/3通过) | sonnet |
| 4 | 方案评审 | 陈正孤(审批官) | sonnet-4-6 | ~4M | 陈方锦(跨项评审) | 1v1 | sonnet |
| 5 | 开发实现 | 陈正飞(cursor-agent) | cursor-local | Cursor订阅 | 陈正孤(PR评审) | 1v1 | sonnet |
| 6 | 测试验证 | 陈正齐(llama-agent) | codex(gpt-5.3) | ~5M | 陈正孤 | 1v1 | sonnet |
| 7 | 部署运维 | 陈正秋(chenzhengqiu) | sonnet-4-6 | ~3M | 陈正孤 | 1v1 | sonnet |
| 8 | 项目管理 | 陈正鹜(main/陈小二) | deepseek-v4-pro | ~6M | 陈方锦 | 1v1 | sonnet |
| 9 | 文档编写 | 陈正长(chenzhengchang) | dashscope/qwen3.6-plus | ~8M | 陈正孤 | 1v1 | sonnet |
| 10 | 售后答疑 | 陈方年(chenfangnian) | ollama 14b | 免费 | 陈正孤(抽查) | 1v1按需 | sonnet |
| 11 | 市场推广 | 陈正色(qwen) | dashscope/glm-4.7 | ~5M | 陈方锦 | 1v1 | sonnet |
| 12 | 合规安全 | 陈方瑟(chenfangse) | sonnet-4-6 | ~2M | 陈正孤(一票否决) | 1v1 | sonnet |

## 二、评审机制分级
| 风险等级 | 工作类型 | 评审方式 | 参与AG |
|---------|---------|---------|--------|
| 🔴 高 | 架构设计、合规安全 | **多AG讨论(3人)** | 执行AG + 陈正孤 + 陈方锦 |
| 🟡 中 | 产品需求、运维、推广 | **1v1评审** | 陈正孤复核 |
| 🟢 低 | 文档、答疑、常规开发 | **1v1评审(轻量)** | 陈正孤/陈方锦抽查 |
| ⚪ 自动 | 代码提交(PR) | **自动化评审** | 陈正孤(GitHub webhook触发) |

## 三、项目管理AG
- **主PM**: 陈正鹜(陈小二) — 编排调度、进度跟踪、状态看板
- **辅助PM**: 陈正落 — 里程碑拆解、AG工时估算
- **成本监控**: 各AG回写Token消耗到Redis，陈正鹜日报汇总
- **产出物**: 周报(Markdown)、里程碑状态(看板)、风险日志(Redis)、成本日报(Token)

## 四、月Token成本估算
| 后端 | 月Token | 成本 | 占比 |
|------|---------|------|------|
| sonnet系 | ~15M | ~$45 | 37% |
| deepseek | ~17M | ~$8.5 | 21% |
| dashscope | ~13M | ~$3.6 | 9% |
| cursor-local | 订阅内 | ~$20/月固定 | — |
| codex(gpt-5.3) | ~5M | 含灵芽 | — |
| ollama | 免费 | $0 | 0% |
| **合计** | **~50M/月** | **~$77/月** | — |

## 五、Benchmark方案
测试模型: deepseek-v4-pro, qwen3.6-plus, glm-4.7, qwen3:14b, qwen3:8b, qwen2.5:14b, qwen2.5:7b, llama3.1:8b

| 维度 | 权重 | 阈值 | 方法 |
|------|------|------|------|
| 指令遵从率 | 30% | ≥85% | 10道多步指令题 |
| 输出准确率 | 30% | ≥80% | 事实/逻辑题 |
| 输出简洁度 | 15% | token效比≥0.5 | 输出信息密度 |
| 工具调用 | 15% | 函数匹配≥80% | 10道function call |
| 格式遵守 | 10% | 模板偏离<20% | 结构比对 |
| **总分** | — | **≥70/100** | <70分降级或淘汰 |

## 六、缺口清单
| 缺口 | AG | 操作 | 优先级 |
|------|-----|------|--------|
| 陈方无(行业洞察) | chenfangwu | gemini KEY+proxy | 🔴 |
| 陈方瑟(合规安全) | chenfangse | 新建AG配置 | 🔴 |
| 陈正长(架构) | chenzhengchang | 改cursor后端 | 🟡 |
| 陈正齐(测试) | llama-agent | 改codex后端 | 🟡 |
| 陈正色(推广) | qwen | 改glm-4.7后端 | 🟡 |
| 陈方年(售后) | chenfangnian | 新建AG,ollama | 🟢 |
| 多AG投票引擎 | — | workflow扩展 | 🔴