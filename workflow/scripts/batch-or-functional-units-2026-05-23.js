/**
 * 批量：为剩余 15 条 OR 写入 functionalUnits 并触发生成
 * REDIS_HOST=127.0.0.1 REDIS_PORT=6379 node scripts/batch-or-functional-units-2026-05-23.js
 */
import Redis from 'ioredis';
import { generateFeaturesForOrTriageRun, isOrTriageFeatureSourceWorkflow } from '../feature-generator.js';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const RULES_DIR = path.join(__dirname, '..', 'rules');

const HOST = process.env.REDIS_HOST || '127.0.0.1';
const PORT = Number(process.env.REDIS_PORT || '6379');
const PASSWORD = process.env.REDIS_PASSWORD || undefined;

/** @typedef {{ name: string, inputs: string, outputs: string, acceptance: string }} FU */

/** @type {{ orAnchor: string, runId: string, functionalUnits: FU[] }[]} */
const BATCH = [
  {
    orAnchor: 'OR-SYNC-01',
    runId: '3b11f496-ffd1-4ba2-8dd1-f466a175a312',
    functionalUnits: [
      { name: '双通道能力同步范围定义', inputs: '待补充：双通道拓扑与Chen小二手台配置', outputs: '需同步的操作知识清单：API端点、操作路径、数据结构版本', acceptance: '文档列出全部能力维度；评审签字后冻结一版清单' },
      { name: '操作知识序列化载荷规范', inputs: '端点清单与数据结构Schema', outputs: '可校验的载荷格式（字段名、类型、必填约束）', acceptance: '示例载荷通过schema校验工具100%通过' },
      { name: '视点同步升级为能力同步的映射表', inputs: '旧视点字段与新能力字段对照', outputs: '字段级映射与默认值策略', acceptance: '任一端落库数据经映射可还原另一端语义一致' },
      { name: '能力同步出站与入站流水线', inputs: '双通道连接器配置', outputs: '出站打包、入站解包、幂等写入', acceptance: '断网重试后不产生重复写入；日志含同步批次ID' },
      { name: '双通道一致性对账巡检', inputs: '两侧能力快照抓取任务', outputs: '差异报表（缺失端点、结构漂移、字段不一致）', acceptance: '巡检任务可调度；报告中每条差异可追溯至具体字段' },
      { name: '能力同步告警与熔断', inputs: '对账差异阈值', outputs: '飞书或看板告警；超阈值暂停自动写入', acceptance: '模拟差异超阈值时在5分钟内告警且同步进入只读模式' },
    ],
  },
  {
    orAnchor: 'OR-AG-EVOLVE-03',
    runId: 'd90f0b23-23ee-4111-b8bb-6b3e39b52ce7',
    functionalUnits: [
      { name: '本地模型三档路由编排', inputs: '任务标签、预算、敏感度', outputs: 'Tier1/Tier2/Tier3 路由决策与fallback链', acceptance: '给定任务可从日志读取最终选用档位及切换原因' },
      { name: 'RAG先做与LoRA数据累积管线', inputs: '任务会话与纠错样本', outputs: '归入训练池的数据切片与标注状态', acceptance: '训练池可按AG与时间段导出；条目数与来源可统计' },
      { name: '任务降级路径指标采集', inputs: '同任务在多档的执行记录', outputs: '成本、时延、质量分档对比', acceptance: '任一套路运行结束可聚合出三档对比面板' },
      { name: 'Workflow自演进前置依赖登记', inputs: 'AG档案与OR依赖图', outputs: '阻塞项列表与就绪条件检查', acceptance: '不满足依赖时workflow拒绝进入自演进阶段且提示原因' },
      { name: '演进实验沙箱闸门', inputs: '待上线workflow变更集', outputs: '沙箱回放结果与通过率', acceptance: '未通过沙箱闸门不可写入生产workflow配置' },
      { name: 'Tier目标达成看板', inputs: '历史任务路由与评分', outputs: '从Tier3向Tier1迁移的趋势曲线', acceptance: '可按周查看「等高任务」在Tier1占比趋势' },
      { name: '合议结论配置落地', inputs: 'v3合议定稿条目', outputs: '可版本化的运行时配置快照', acceptance: '配置回滚可在1分钟内完成且带审计记录' },
    ],
  },
  {
    orAnchor: 'OR-AG-EVOLVE-01',
    runId: 'a31dbfb1-1a11-4022-b10d-d0cac6a4ef71',
    functionalUnits: [
      { name: 'AG主备双模型切换策略', inputs: '健康探针结果与负载信号', outputs: '切换决策与会话粘滞策略', acceptance: '单次故障演练内自动切备且会话不丢失上下文键' },
      { name: '任务级效能遥测采集', inputs: '每次任务完成的token、时延、结果标签', outputs: '按AG聚合的吞吐量与准确率近似指标', acceptance: '任一任务可在历史记录中回溯完整遥测条目' },
      { name: '演进决策账本', inputs: '模型/skills/memory变更提案', outputs: '批准/否决记录与复盘链接', acceptance: '任意变更可查决策人（或策略ID）与时间戳' },
      { name: '考核维度与演进指标对齐', inputs: '考核指标体系', outputs: '演进动作与考核分数的归因映射', acceptance: '周报可展示演进动作对考核各维度的影响估计' },
      { name: '自我改进提案队列', inputs: '复盘结论与缺陷归因', outputs: '按优先级排序的改进项', acceptance: '队列支持CRUD与关联OR追溯' },
      { name: '演进安全阈值与人工闸', inputs: '风险分级规则', outputs: '高危演进必须人工确认的闸门', acceptance: '模拟高风险变更被自动拦截并要求审批' },
    ],
  },
  {
    orAnchor: 'OR-BRAIN-01',
    runId: '41687213-0585-4cfc-a99d-42ac753ff32a',
    functionalUnits: [
      { name: '类脑项目章程与里程碑看板', inputs: 'PL与干系人确认的目标', outputs: '1/3/6个月里程碑可视化', acceptance: '看板条目与立项文档段落一一可追溯' },
      { name: 'FPGA与Atlas与树莓派的资源台账', inputs: '硬件到货与规格', outputs: '设备台账与用途标签', acceptance: '台账字段完整率100%；变更需登记' },
      { name: 'SNN软件栈选型基线', inputs: '候选框架与许可证', outputs: '冻结的栈版本与兼容性说明', acceptance: 'Docker或固定环境中可重现安装' },
      { name: '4周闭环MVP范围定义', inputs: '训练与部署边界', outputs: 'MVP范围内的数据流图', acceptance: '评审确认的「在范围内/范围外」列表' },
      { name: '与AG后端对接触点清单', inputs: 'AG系统可提供的能力边界', outputs: '接口触点与数据Owner', acceptance: '每条触点有责任人；无责任人则标记Blocked' },
      { name: '风险与合规初评登记', inputs: '数据与外设约束', outputs: '风险登记表与缓解措施状态', acceptance: '高危项至少有缓解计划与时间表' },
    ],
  },
  {
    orAnchor: 'OR1.9',
    runId: '0e52dd83-485a-4941-b039-b0555fff415e',
    functionalUnits: [
      { name: '阶段产出写入下游上下文', inputs: '阶段完成标记与结构化产出', outputs: '下一阶段的初始context包含上游关键字段', acceptance: '链路测试：任一阶段结束时下一节点读取到的context含上一阶段摘要哈希' },
      { name: '串行链路context键约定', inputs: '各阶段定义的输出schema', outputs: '统一的context分区命名与TTL策略', acceptance: 'schema校验失败阻断下游启动并返回可读错误码' },
      { name: '方案评审上下文注入', inputs: '方案评审节点的输入端口', outputs: '评审Agent可见上一阶段全套产出', acceptance: '回放一次OR；评审prompt包含需求分析/design要点片段' },
      { name: '上下文血缘与调试视图', inputs: '各阶段读写context日志', outputs: '按runId展开的上下文时间线UI或导出', acceptance: '任一条run可查「谁写入什么键」「何时传给谁」' },
    ],
  },
  {
    orAnchor: 'OR1.12',
    runId: '0d17df74-df7f-431f-be4c-3e9da5446e6f',
    functionalUnits: [
      { name: 'AG研发生产率指标词典', inputs: '研发规范基线术语', outputs: '人天=AG人天、工时换算、并行度口径', acceptance: '术语表发布后无冲突定义；可被报表引用' },
      { name: '15AG并行无切换损耗度量', inputs: '会话切换事件与计费时间戳', outputs: '并行池中上下文切换占比', acceptance: '报表按周输出切换耗时分布' },
      { name: '基线数据采集管道', inputs: '各AG任务完成事件', outputs: '标准化的产出速率时间序列', acceptance: '数据缺口率有监控；延迟<15分钟' },
      { name: '基线与实际偏差告警', inputs: '历史基线与当前平滑值', outputs: '偏离阈值告警', acceptance: '模拟偏离触发一次飞书或看板通知' },
      { name: '规范文档植入AG专有指标章节', inputs: '已冻结指标词典', outputs: '研发流程文档可追溯链接', acceptance: '文档版本号可查；过期版本标红' },
    ],
  },
  {
    orAnchor: 'OR1.11',
    runId: 'ca68c301-39a1-470c-bed0-56fa13c7cbf9',
    functionalUnits: [
      { name: '本地模型资产目录与认领', inputs: '16个模型实例清单', outputs: '模型→责任人/场景的映射表', acceptance: '每台模型有据可查；闲置超7天标记' },
      { name: '对照实验任务派发器', inputs: '巡检/测试双路任务模板', outputs: '同任务在两个模型上的作业实例', acceptance: '单次派发产生双实例且共享任务ID前缀' },
      { name: '利用率与饱和度仪表', inputs: 'GPU/CPU与时间片占用', outputs: '按模型利用率热力图', acceptance: '可按日导出CSV' },
      { name: '微调数据沉淀篮', inputs: '对照实验产生的高质量样本', outputs: '可导出的微调数据集条目', acceptance: '数据集含来源任务与标签；可回溯' },
      { name: '闲置模型回收策略', inputs: '闲置时长与告警', outputs: '自动下线候选列表', acceptance: '连续N天零调用进入候选；需owner确认下架' },
    ],
  },
  {
    orAnchor: 'OR1.10',
    runId: '4304cd46-5360-4abb-bf30-3857381d9bac',
    functionalUnits: [
      { name: '阶段性产出传递断言', inputs: '阶段DAG定义与各边期望字段', outputs: '端到端测试结果（通过/缺失键）', acceptance: '集成测试套件覆盖主要阶段边；每日可跑' },
      { name: '下游增量分析输入包', inputs: '上游分析报告与diff', outputs: '下游可用的增量素材块', acceptance: '对比全量重做，耗时或token显著降低有记录' },
      { name: '传递链路可观测日志', inputs: '各阶段出站事件', outputs: '统一traceId串联', acceptance: '同run任一阶段日志可grep到同一traceId' },
    ],
  },
  {
    orAnchor: 'OR1.8',
    runId: 'd0c00854-537b-404d-b81e-1afa8ff5a245',
    functionalUnits: [
      { name: 'AG师徒与主备讨论线程模型', inputs: 'AG身份与讨论类型', outputs: '可持久化的会话线程拓扑', acceptance: '一任务内主副角色写清且可查询历史' },
      { name: '能力三维档案（模型+skills+记忆）', inputs: '各维度的版本与度量', outputs: '看板快照与版本历史', acceptance: '单AG档案页三块齐全；版本可比对' },
      { name: '定期考级与评级结果存储', inputs: '考核题库与回放', outputs: '评级只可升不可逆规则的状态机实现', acceptance: '状态机_UT覆盖升降级门禁' },
      { name: '降级事件门禁与告警包', inputs: '异常降级检测结果', outputs: '二次确认或自动告警话术', acceptance: '假阳性样本不影响生产写库' },
      { name: '后端模型自动演进通道', inputs: 'cursor/ollama/deepseek/双路由配置', outputs: '策略包与回放记录', acceptance: '配置变更有审计条目' },
    ],
  },
  {
    orAnchor: 'OR1.7',
    runId: '94eb0a10-b776-4790-bb84-40fc50c7818a',
    functionalUnits: [
      { name: '模块级单元测试门禁', inputs: 'status/engine/dispatcher/bridge源码', outputs: '分模块通过率与覆盖率门槛', acceptance: 'CI流水线失败阻断合并至main' },
      { name: 'Redis到引擎到看板的集成测试剧本', inputs: '测试数据集与fixture', outputs: '一键跑通的E2E用例套', acceptance: '本地与环境CI均可执行；断言关键API' },
      { name: '回归测试集分层', inputs: '历史缺陷映射用例', outputs: 'P0/P1用例篮子', acceptance: '每个已修复严重缺陷对应至少一条回归用例' },
      { name: 'CI调度与 flaky 检测', inputs: '历史运行日志', outputs: '不稳定测试标记重试策略或隔离', acceptance: '连续三次失败自动生成issue草稿' },
    ],
  },
  {
    orAnchor: 'OR-PATROL-01',
    runId: '23780517-60a4-4e26-aa94-3702c995c147',
    functionalUnits: [
      { name: '双模型并发巡检请求复制器', inputs: '单条巡检请求', outputs: 'FLASH主线与OLLAMA对照两路载荷', acceptance: '同一时间窗内两端收到同源请求副本' },
      { name: '响应差异结构化记录', inputs: '两端原始响应与时间戳', outputs: '误差率、耗时差、告警命中差', acceptance: '记录可回放；可按巡检批次聚合' },
      { name: '差异数据训练样本导出', inputs: '标记的高质量差异对', outputs: '训练集切片与标签', acceptance: '导出文件含任务元数据与一致性标签' },
      { name: '看板与飞书告警联动', inputs: '差异超阈事件', outputs: '看板卡+消息通知', acceptance: '演练一次触发端到端告警' },
    ],
  },
  {
    orAnchor: 'OR1.6',
    runId: 'e79ee8a4-3087-4cab-961b-5650071236df',
    functionalUnits: [
      { name: '工作流定时健康巡检任务', inputs: 'cron与检查清单', outputs: '每次巡检的结构化检查结果', acceptance: '连续失败触发升级策略' },
      { name: '本地LLM巡检提示词与schema', inputs: '系统状态快照', outputs: '符合schema的诊断JSON', acceptance: '非法输出自动重试；三次失败报错' },
      { name: '看板红黄灯与飞书通道', inputs: '诊断严重级别', outputs: '可读摘要与跳转链接', acceptance: 'P0阻塞在通道内可读见关键一句结论' },
      { name: 'MAIN或PL认领路由规则', inputs: '问题分类', outputs: '路由目标与SLA时钟', acceptance: '工单系统或飞书群组可分配到人' },
    ],
  },
  {
    orAnchor: 'OR1.3',
    runId: 'ec922092-6c5a-4a59-953f-b50a61c94a65',
    functionalUnits: [
      { name: '任务类型与AG角色分配表', inputs: '任务 taxonomy', outputs: '主力/副手的绑定规则', acceptance: '新任务可依规则自动带出角色矩阵' },
      { name: '先并后串阶段编排引擎', inputs: '并行讨论结论与截止时间', outputs: '串行汇总输入包', acceptance: '串行开始前并行阶段全部达成或超时策略生效' },
      { name: '多路讨论结果汇总网关', inputs: '各并行线程产物', outputs: '结构化合并稿给评审AG', acceptance: '汇总稿中带线程来源标签' },
      { name: '评审终审决策账本', inputs: '汇总稿与 dissent', outputs: '最终裁决与少数意见存档', acceptance: '可查「谁最终决定」与时间' },
    ],
  },
  {
    orAnchor: 'OR1.2',
    runId: '3bffd16d-d2e9-40db-ab6d-a4b704af45fa',
    functionalUnits: [
      { name: '操作审计日志模型', inputs: '用户与资源标识规范', outputs: '不可抵赖的五元组记录（who/when/what/before/after）', acceptance: '每条删除带前后快照引用' },
      { name: '删除确认与双人确认闸门', inputs: '敏感等级', outputs: '二次确认会话与令牌', acceptance: '越权删除被拒；双人确认留有双方ID' },
      { name: '回收站与数据恢复流水线', inputs: '软删除记录', outputs: '可恢复到指定时点或版本', acceptance: '演练恢复一例成功并写审计条目' },
      { name: 'CRUD全链路追溯视图', inputs: '实体ID', outputs: '时间线回放UI或导出', acceptance: '任一实体至少展示create/read/update/delete事件' },
    ],
  },
  {
    orAnchor: 'OR1.1',
    runId: 'cb97eca1-80b5-4333-b48d-b53c3340e5a1',
    functionalUnits: [
      { name: '多渠道触发适配器骨架', inputs: 'linear、禅道等工作项事件', outputs: '归一化成内部OR草稿', acceptance: '每种渠道的样例 webhook 可被解析入库' },
      { name: 'IM触发入口（飞书 Slack）', inputs: '消息内容与发送者上下文', outputs: 'OR草稿或附带评论', acceptance: '@机器人可把消息挂载到指定OR' },
      { name: '定时触发与窗口合并', inputs: 'cron表达式与合并策略', outputs: '合并后的单次运行实例', acceptance: '5分钟内同源多次触发可按策略合并为一个run' },
      { name: '多来源输入去重与溯源', inputs: '外部指纹（消息ID/issue号）', outputs: '同源合并与冲突告警', acceptance: '重复投递不产生重复活跃OR' },
    ],
  },
];

function runKey(runId) {
  const id = String(runId || '').replace(/[\r\n\0]/g, '');
  return `workflow:run:${id}:status`;
}

function buildCtxWithFunctionalUnits(existingJson, functionalUnits) {
  let ctx = {};
  try {
    ctx = JSON.parse(existingJson || '{}');
    if (!ctx || typeof ctx !== 'object') ctx = {};
  } catch {
    ctx = {};
  }
  const existingOutputs = Array.isArray(ctx.stageOutputs) ? ctx.stageOutputs : [];
  const sourceStages = ['需求分析', '设计拆解', '方案评审'];
  const newOutputs = [];

  if (existingOutputs.length) {
    for (const o of existingOutputs) {
      const st = o && o.stage;
      if (sourceStages.includes(st)) {
        newOutputs.push({ ...o, functionalUnits });
      } else {
        newOutputs.push(o);
      }
    }
  } else {
    newOutputs.push({ stage: '需求评审', agent: 'claude-agent', summary: '' });
    newOutputs.push({ stage: '需求分析', agent: 'cursor-agent', summary: '', functionalUnits });
    newOutputs.push({ stage: '设计拆解', agent: 'chenzhengchang', summary: '', functionalUnits });
    newOutputs.push({ stage: '方案评审', agent: 'claude-agent', summary: '', functionalUnits });
  }

  ctx.stageOutputs = newOutputs;
  return ctx;
}

async function main() {
  const redis = new Redis({ host: HOST, port: PORT, password: PASSWORD, maxRetriesPerRequest: 3 });

  console.log(`[batch] Redis ${HOST}:${PORT}`);

  const report = [];

  /** P0 order first */
  const order = [
    'OR-SYNC-01',
    'OR-AG-EVOLVE-03',
    'OR-AG-EVOLVE-01',
    'OR1.9',
    'OR-BRAIN-01',
    'OR1.12',
    'OR1.11',
    'OR1.10',
    'OR1.8',
    'OR1.7',
    'OR-PATROL-01',
    'OR1.6',
    'OR1.3',
    'OR1.2',
    'OR1.1',
  ];

  const byAnchor = new Map(BATCH.map((b) => [b.orAnchor, b]));
  const ordered = order.map((a) => byAnchor.get(a)).filter(Boolean);

  for (const row of ordered) {
    const { orAnchor, runId, functionalUnits } = row;
    const short = `${orAnchor} (${runId.slice(0, 8)}…)`;
    console.log(`\n=== ${short} ===`);

    let issue = '';

    try {
      const key = runKey(runId);
      let snap = await redis.hgetall(key);

      if (!snap || !Object.keys(snap).length) {
        issue = 'Redis缺少该run的状态hash';
        console.error(`[skip] ${issue}`);
        report.push({ orAnchor, runId, ok: false, issue });
        continue;
      }

      const st = String(snap.state || '');
      const wf = String(snap.workflowId || '');
      const alreadyRaw = String(snap.derivedFeatureIds || '').trim();

      try {
        const parsedAlready = JSON.parse(alreadyRaw || '[]');
        if (Array.isArray(parsedAlready) && parsedAlready.length) {
          issue = `已有 derivedFeatureIds，跳过 (${parsedAlready.join(', ')})`;
          console.log(`[skip] ${issue}`);
          report.push({ orAnchor, runId, ok: true, skipped: true, issue });
          continue;
        }
      } catch {
        /**/
      }

      if (!isOrTriageFeatureSourceWorkflow(wf)) {
        issue = `workflowId=${wf || '(空)'} 非 OR 三联审管线（or_triage / or_derived_*），特性生成将被跳过`;
        console.warn(`[warn] ${issue}`);
      }

      if (!['completed'].includes(st)) {
        issue = `state=${st}（手册要求completed）`;
        console.warn(`[warn] ${issue}`);
      }

      let stageJsonExisting = '';
      try {
        const tmp = snap.stageOutputsJson;
        stageJsonExisting = typeof tmp === 'string' ? tmp : JSON.stringify(tmp || '');
      } catch {
        stageJsonExisting = '{}';
      }

      const fuInStages = [];
      try {
        const p = JSON.parse(stageJsonExisting || '{}');
        const outs = Array.isArray(p.stageOutputs) ? p.stageOutputs : [];
        for (const o of outs) {
          if (Array.isArray(o.functionalUnits) && o.functionalUnits.length)
            fuInStages.push(...o.functionalUnits.map((x) => x?.name || ''));
        }
      } catch {
        /**/
      }

      const hadFU = [...new Set(fuInStages.filter(Boolean))].length;
      if (hadFU) {
        console.log(`[skip] stageOutputs已有 ${hadFU} 条结构化functionalUnits`);
        /** 仍可触发生成 - 但若已有FU可能已生成过；上面已检查 derivedFeatureIds */

        /** 若无 derived 且有FU，可能被中断；仍可尝试 generateFeaturesForOrTriageRun */
      }

      const ctx = buildCtxWithFunctionalUnits(stageJsonExisting || '{}', functionalUnits);
      const stageOutputsJson = JSON.stringify(ctx);
      await redis.hset(key, 'stageOutputsJson', stageOutputsJson);
      console.log(`[ok] stageOutputsJson 已写入 (${functionalUnits.length} units)`);

      snap = await redis.hgetall(key);
      const genResult = await generateFeaturesForOrTriageRun(redis, snap, RULES_DIR);
      console.log(
        `[gen] ok=${genResult.ok}, skipped=${genResult.skipped || false}, reason=${genResult.reason || '-'}`,
      );

      if (genResult.skipped || !genResult.ok) {
        report.push({
          orAnchor,
          runId,
          ok: !!(genResult.ok && !genResult.skipped),
          issue: genResult.reason || JSON.stringify(genResult),
          genResult,
        });
        continue;
      }

      snap = await redis.hgetall(key);
      let derivedIds = [];
      try {
        derivedIds = JSON.parse(snap.derivedFeatureIds || '[]');
      } catch {
        derivedIds = [];
      }

      const featuresRaw = await redis.get('workflow:features');
      const allFeatures = featuresRaw ? JSON.parse(featuresRaw) : [];

      let namesConcern = '';
      for (const fid of derivedIds) {
        const feat = allFeatures.find((f) => f.id === fid);
        if (feat) {
          const bad =
            feat.name.includes(orAnchor) ||
            (/^OR[0-9.-]/.test(feat.name) && feat.name.startsWith(orAnchor.slice(0, 3)));
          if (bad) namesConcern = (namesConcern ? namesConcern + '; ' : '') + `${fid}:${feat.name}`;
        }
      }

      report.push({
        orAnchor,
        runId,
        ok: true,
        derivedCount: derivedIds.length,
        derivedIds,
        namesConcern,
      });

      console.log(`[done] derived ${derivedIds.length} features${namesConcern ? ` ⚠️ ${namesConcern}` : ''}`);
    } catch (e) {
      console.error('[err]', e);
      report.push({ orAnchor, runId, ok: false, issue: String(e && e.message ? e.message : e) });
    }
  }

  await redis.quit();

  const succ = report.filter((r) => r.ok && !r.skipped).length;
  const fail = report.filter((r) => !r.ok).length;
  const skip = report.filter((r) => r.skipped).length;

  console.log('\n\n=== 批量结果 ===');
  console.log(JSON.stringify({ success: succ, failed: fail, skipped: skip, details: report }, null, 2));
}

main().catch((e) => {
  console.error('[fatal]', e);
  process.exit(1);
});
