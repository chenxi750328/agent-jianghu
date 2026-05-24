# 项目经验教训

## #001: 方案设计遗漏 Stage 上下文传递（2026-05-22）

### 问题描述
工作流引擎的串行 stage 之间缺少上一阶段输出的传递机制。每个 AG 拿到的是原始 OR 文本，无法基于上游分析结果做增量工作，导致评审、分析等阶段形同虚设。

### 根因分析
1. **方案设计阶段遗漏数据流设计**：架构文档只描述了模块静态结构和控制流（哪个 stage 触发哪个 AG），没有定义各 stage 的输入输出契约和数据传递方式。
2. **评审阶段缺乏校验基础**：陈正孤（claude-agent）评审时依靠的是架构文档，文档中不包含数据流细节，评审员无法发现缺陷。
3. **实现阶段未反馈评审缺陷**：陈正飞（cursor-agent）写 engine 代码时虽然实现了正确的状态机，但没有把上一阶段输出放入 context。他在实现时发现了本问题但没有反馈给评审环节。

### 参与 AG
| AG | 角色 | 当时做了什么 | 遗漏了什么 |
|----|------|------------|----------|
| 陈小二/PRO | 方案设计 | 模块结构、API、规则系统 | 各 stage 间数据流定义 |
| 陈正孤/claude | 方案评审 | 审了架构和模块划分 | 缺少输入输出契约无法审数据流 |
| 陈正飞/cursor | 代码实现 | engine/status/bridge 全栈 | 实现了状态机但没传 context |

### 影响范围
- OR1.1 ~ OR1.9 全部评审阶段产出无效（AG 拿不到上游上下文）
- 直到陈正水（PL）修复才真正打通全链路

### 改进措施（20字）
1. 方案设计文档必须包含组件间数据流图（输入/输出/传递路径）
2. 评审必须有明确的校验清单（Checklist），其中「跨阶段数据传递」为必检项
3. 集成测试必须覆盖阶段间数据传递端到端验证
4. 发现缺陷的 AG 有义务反馈给评审环节（不能只在实现中绕过去）

### 修复人
陈正水（workflow PL），在 engine.js 中增加 `appendStageOutput` 函数，将每阶段产出追加到 context.stageOutputs 数组传递给下一个 stage。

### 修复验证
- npm test 新增 engine-stage-context.test.js 测试
- OR1.10 完整走通 4 阶段全链路

## #002: 模板字符串内嵌 JS 语法错误导致看板白屏（2026-05-22）

### 问题描述
看板页面在浏览器中一直显示「检测中…」，后端 API 正常（curl 返回 200）。浏览器 Console 报 `SyntaxError: Invalid or unexpected token at status:682:10`。

### 根因分析
1. **直接原因**：status.js 中 `BOARD_HTML` 是一个 ES6 模板字符串（backtick），其内嵌的 `<script>` 标签中有 JS 代码使用 `\n` 做字符串转义。Node 在编译模板字符串时将 `\n` 转为真实换行符（0x0A），导致前端 JS 语法错误——字符串字面量意外跨行。

2. **为什么穿透了测试**：`node --check status.js` 只校验模块级语法，不校验模板字符串内的前端 JS 语法。这是测试覆盖盲区——缺少「HTML 内嵌 JS 语法校验」步骤。

3. **为什么穿透了评审**：代码 Review Checklist 缺「模板字符串内嵌的 JS 语法校验」项。评审关注架构和逻辑，未逐行检查嵌入的脚本。

4. **为什么穿透了自测**：改代码后只跑 `node --check`，未在浏览器打开看板做 smoke test。

### 流程缺陷
| 防线 | 应有机制 | 实际缺口 |
|------|---------|---------|
| 测试 | HTML 内嵌 JS 语法校验 | `node --check` 不覆盖模板字符串内 JS |
| 代码 Review | Checklist 含「前端 JS 语法校验」 | 缺失此项 |
| 自测 | 浏览器 smoke test | 只做后端语法检查 |

### 改进措施
1. **代码 Review Checklist**（code-review.md）新增：「模板字符串内嵌 JS 语法已校验——不依赖转义字符，改用变量引用」
2. **测试**：加 CI 步骤校验 HTML 中内嵌 JS 语法（eval script content）
3. **自测**：改完 status.js 必须在浏览器开看板验证，不是光跑 node --check
4. **缺陷密度**：本缺陷 #002，code review 未检出，缺陷率统计更新
5. **自动化**：在 CI 加 step：`curl localhost:19801/api/workflow/status | extract <script> | node -e`

### 修复人
陈正飞（cursor-agent）

### 修复验证
- 浏览器打开看板正常渲染
- `node -e 'eval(extractScript(curl dashboard))'` 无语法错误

## #003: feature-generator 仅从 OR 正文摘标题，未消费阶段产出（2026-05-22）

### 要点
- `feature-generator.js` 必须把 **需求分析 / 设计拆解 / 方案评审** 写入的 `summary` 当成需求分解源头，而不是对 OR 再做一层 bullet 正则。
- 若在上述阶段 `summary` 中输出如下机器可读块，`generateFeaturesForOrTriageRun` 会稳定拆出特性并写入 Redis + `rules/`：

````markdown
```json
[
  { "name":"功能单元名", "inputs":"…", "outputs":"…", "acceptance":"…" }
]
```
````

也可用 `{ "functionalUnits": [ … ] }` 包装对象；中英文键名（如 `验收标准`/`名称`/`输入`/`输出`）均被归一。
- bridge 若从 `stageSummary` 中解析出 fenced JSON，会在 `/spawn` 响应里附带 `functionalUnits`，engine 将其写入对应 `stageOutputs` 条目；`collectFeatureUnitsFromStageOutputs` 优先读该结构化字段。
- **不再**在未解析出任何拆解时退回「单行 OR 标题当唯一特性」，避免特性列表变成 OR 的复制品。

## #004: TR/DCP 评审缺席与 PM Gate 未收口（2026-05-24）

### 问题描述
架构 checklist 标「已通过团队评审」，但 OR1.1 基线实测：`or_derived` 多 run 并行、`derivedFeatureIds` 空仍标 completed、PM 手改 Redis。规范已有 IPD 对标与 TR 表，但 TR1 过轻、TR2 无运维列席、DCP4 引 TR4A 却无 TR4A 行；**无人负责召集签字与关差距**。

### 根因分析
1. **RACI 缺口**：规范由 PL + 分域 AG 分写，跨项目 PM 未担任 Gate 管理员。
2. **KPI 错位**：PM 考核 OR 落地率，未考核基线 OR 真 derived。
3. **参考文档未闭环**：`业界规范参考.md` §7 差距表无 owner 消项。

### 改进措施
1. `集成研发规范.md` 增 §1.3 PM Gate（陈小二）、§1.4 副总裁（陈小五）、§1.5 签字矩阵、§9 TR4A 与参与者修订。
2. `PM_项目目标与计划.md` 增 Gate deliverable G1～G3 与基线 OR KPI；**TR 通过须 VP 签字**。
3. `checklists/pm.md` v1.1+：TR1 验收可衡量 + Gate 组织项 + 路径 2 汇报铁律。
4. `docs/副总裁角色章程_陈小五.md`：执行/验收分离，Cursor 常驻 VP。

### 验证
- 下一次 architecture / 基线 OR 评审须附 §1.5 参与者纪要 + **副总裁 VP 签字**；缺席 TR 无效。

## #005: 看板特性矩阵须过滤 `archived`（2026-05-24）

### 问题描述
CLEAN-001 已在 Redis 将 89 条 bulk 特性标 `archived:true`，但 `status.js` 的 `renderFeatures()` 仍渲染全部条目，导致看板满屏「规划中」卡片；AG/总裁误以为清场未生效。

### 行为变更（**所有 AG 须知晓**）
- **数据**：`GET /api/features` 仍返回**全量**（含 archived）；KPI/脚本须用 `not x.archived` 过滤（见 CEO-KPI K2）。
- **UI**：`GET /api/workflow/status` 特性矩阵仅展示 **`archived` 未设或为 false** 的条目；标题显示「N 活跃 · M 已归档隐藏」。
- **实现**：`BOARD_HTML` 内 `visibleFeatures()` → `renderFeatures()` / `populateFeatSelectors()`。
- **文件**：`workflow/status.js`（2026-05-24，VP 陈小五代改；PM 须补 PR/测试）。

### AG 操作注意
1. **验 KPI / 写报告**：curl features 后过滤 archived，勿用 UI 卡片总数。
2. **改看板 UI**：改完须 `systemctl restart workflow-engine` + 浏览器打开 `/api/workflow/status` 验卡片数。
3. **归档特性**：仍用 `PUT /api/features` 设 `archived:true`（`kanban-cleanup-v1.js`）；UI 会自动隐藏，API 仍保留记录。

### 验证
- `curl /api/features | jq '[.[]|select(.archived!=true)]|length'` → 3（当前基线）
- 看板特性区 `.ft-card` 数量 = 活跃数（硬刷新）
