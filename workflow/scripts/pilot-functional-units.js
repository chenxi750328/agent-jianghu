/**
 * 试点脚本：为 3 条 P0 OR 写入 functionalUnits 并触发特性生成
 * 用法: node scripts/pilot-functional-units.js
 */
import Redis from 'ioredis';
import { generateFeaturesForOrTriageRun } from '../feature-generator.js';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const RULES_DIR = path.join(__dirname, '..', 'rules');

const HOST = process.env.REDIS_HOST || 'agent-jianghu.online';
const PORT = Number(process.env.REDIS_PORT || '16379');
const PASSWORD = process.env.REDIS_PASSWORD || undefined;

const PILOT_RUNS = [
  {
    orAnchor: 'OR-ISSUE-01',
    runId: '69b0e07f-92dc-453a-876c-dfcf2cad9d2f',
    functionalUnits: [
      {
        name: '看板问题单Tab与列表视图',
        inputs: '问题单数据（来源：手动创建、git issue同步、linear同步）',
        outputs: '看板上可独立展示的问题单列表视图，支持筛选和排序',
        acceptance: '看板新增「问题单」Tab，点击可切换；列表展示问题单标题、状态、来源、关联OR数'
      },
      {
        name: '看板手动创建问题单',
        inputs: '用户在问题单Tab点击「新建」，填写标题、描述、优先级',
        outputs: '新问题单记录写入存储，在看板列表即时可见',
        acceptance: '看板上可直接创建问题单，必填字段校验通过，创建后立即出现在列表中'
      },
      {
        name: 'Git Issue同步到看板问题单',
        inputs: 'GitHub/lab仓库issue webhook或定时拉取',
        outputs: 'git issue以问题单形式同步到看板，字段映射（title→标题，body→描述，labels→优先级）',
        acceptance: '新建git issue后30s内自动出现在看板问题单列表；关闭git issue后看板问题单状态同步更新'
      },
      {
        name: '问题单与OR关联管理',
        inputs: '问题单ID + OR ID列表',
        outputs: '双向关联关系：问题单详情展示关联的OR列表，OR详情可追溯来源问题单',
        acceptance: '1个问题单可关联N个OR修复；支持从问题单快速创建关联OR'
      },
      {
        name: '问题单状态闭环同步',
        inputs: '看板问题单状态变更事件',
        outputs: '自动同步到对应git issue状态（open/closed）；反之亦然',
        acceptance: '看板标记问题单为「已关闭」后，对应git issue自动closed；git issue关闭后看板问题单自动标记完成'
      }
    ]
  },
  {
    orAnchor: 'OR-ACP-HOTSTART',
    runId: '9e95755f-e30e-4b90-a816-75afaa357176',
    functionalUnits: [
      {
        name: 'Session Pool槽位管理',
        inputs: 'ACP会话创建/销毁事件',
        outputs: '固定槽位数（2个）的会话池，支持原子claim和release操作',
        acceptance: '池中始终维持最多2个预热会话；claim操作无竞态条件；release后槽位可立即复用'
      },
      {
        name: 'Session双重过期保护',
        inputs: '会话最后一次使用时间戳',
        outputs: '两层过期判断：20分钟上次使用过期 + SESSION_EXPIRED错误兜底重建',
        acceptance: '闲置超20分钟的会话自动标记为过期并销毁；收到SESSION_EXPIRED错误时自动重建会话，不中断任务'
      },
      {
        name: 'ACP热启动集成改造',
        inputs: 'cursor-acp-wrapper.js现有代码',
        outputs: 'wrapper改为优先从session-manager.js的池中claim会话，池空时fallback到新创建',
        acceptance: '同一AG连续两次任务调用，第二次无需等待冷启动；首响应时间从60-75s降至5s以内'
      },
      {
        name: 'Session-Manager健康监控',
        inputs: '会话池状态（active/idle/expired数量）',
        outputs: '实时健康指标：池水位、命中率、平均获得耗时',
        acceptance: '看板可查看session pool状态；命中率低于50%时触发告警'
      }
    ]
  },
  {
    orAnchor: 'OR-AG-EVOLVE-02',
    runId: 'e27a0fce-2d9c-47f7-9696-c51a8b3d6316',
    functionalUnits: [
      {
        name: 'AG模型选择能力评估',
        inputs: 'AG每次任务的实际模型调用记录（model_id、token数、耗时、成本）',
        outputs: '按模型分组的token/元比值、准确率统计',
        acceptance: '每AG可查看自己各模型的成本-效果画像；支持多模型横向对比'
      },
      {
        name: 'AG记忆质量追踪',
        inputs: '每次记忆检索的命中/未命中记录、纠错次数',
        outputs: '记忆覆盖率、纠错循环次数趋势',
        acceptance: '记忆覆盖率低于阈值时自动触发记忆整理；纠错循环>3次时标记为记忆退化'
      },
      {
        name: 'AG工具使用效率统计',
        inputs: '每次任务中的工具调用记录（工具名、调用次数、成功/失败）',
        outputs: '工具调用成功率、平均每次任务工具调用次数',
        acceptance: '每个AG可查看自己的工具效率仪表板；成功率低于80%时告警'
      },
      {
        name: 'AG成本消耗仪表板',
        inputs: '每次任务的token消耗、模型单价',
        outputs: '日均token/任务、日均成本消耗',
        acceptance: '看板展示每AG成本趋势；成本偏离历史基线50%时告警'
      },
      {
        name: 'AG自我纠错能力监控',
        inputs: 'AG在任务中发起的纠错事件（纠正了什么、是否正确）',
        outputs: '纠错百分比、纠错后成功率',
        acceptance: '纠错百分比持续下降时标记为能力退化；触发能力重新评估'
      },
      {
        name: 'AG上下文管理效率',
        inputs: '每次任务的上下文窗口使用量、截断事件',
        outputs: '上下文截断率、平均上下文利用率',
        acceptance: '截断率超过20%时标记为上下文管理问题；触发上下文策略优化建议'
      },
      {
        name: 'AG能力档案生成',
        inputs: '上述所有维度的历史统计数据',
        outputs: '每AG独立的能力档案（model history + skill tree + memory stats）',
        acceptance: '看板可查看任意AG的能力档案，包含所有P0/P1维度的当前值和历史趋势'
      },
      {
        name: 'AG能力下降自动告警',
        inputs: '实时能力指标偏离基线阈值',
        outputs: '飞书/看板告警通知，包含具体能力维度和偏离幅度',
        acceptance: '任何P0维度（准确率/成本/速度）偏离基线30%时3分钟内发出告警'
      },
      {
        name: 'AG演进日志审计',
        inputs: 'AG能力变更事件（模型切换、记忆更新、工具新增等）',
        outputs: '结构化审计日志写入audit log，包含时间戳、变更内容、触发人',
        acceptance: '任意AG的能力变更可追溯审计；日志不可篡改'
      }
    ]
  }
];

function runKey(runId) {
  const id = String(runId || '').replace(/[\r\n\0]/g, '');
  return `workflow:run:${id}:status`;
}

async function main() {
  const redis = new Redis({ host: HOST, port: PORT, password: PASSWORD, maxRetriesPerRequest: 3 });
  console.log(`[pilot] Connected to Redis ${HOST}:${PORT}`);

  const results = [];
  
  for (const pilot of PILOT_RUNS) {
    const t0 = Date.now();
    console.log(`\n=== 试点 ${pilot.orAnchor} (${pilot.runId.slice(0, 8)}…) ===`);
    
    // Step 1: Read current state
    const key = runKey(pilot.runId);
    let snap = await redis.hgetall(key);
    console.log(`[1] 当前 state=${snap.state}, orAnchor=${snap.orAnchor}`);
    
    // Step 2: Build stageOutputsJson with functionalUnits
    // The feature generator collects from '需求分析', '设计拆解', '方案评审' stages
    let ctx = {};
    try {
      ctx = JSON.parse(snap.stageOutputsJson || '{}');
      if (!ctx || typeof ctx !== 'object') ctx = {};
    } catch {
      ctx = {};
    }
    
    const existingOutputs = Array.isArray(ctx.stageOutputs) ? ctx.stageOutputs : [];
    
    // Update the decomposition source stages with functionalUnits
    const sourceStages = ['需求分析', '设计拆解', '方案评审'];
    const newOutputs = [];
    for (const o of existingOutputs) {
      if (sourceStages.includes(o.stage)) {
        newOutputs.push({ ...o, functionalUnits: pilot.functionalUnits });
      } else {
        newOutputs.push(o);
      }
    }
    
    // If there are no existing stageOutputs (common), create them
    if (!existingOutputs.length) {
      newOutputs.push({ stage: '需求评审', agent: 'claude-agent', summary: '' });
      newOutputs.push({ stage: '需求分析', agent: 'cursor-agent', summary: '', functionalUnits: pilot.functionalUnits });
      newOutputs.push({ stage: '设计拆解', agent: 'chenzhengchang', summary: '', functionalUnits: pilot.functionalUnits });
      newOutputs.push({ stage: '方案评审', agent: 'claude-agent', summary: '', functionalUnits: pilot.functionalUnits });
    }
    
    ctx.stageOutputs = newOutputs;
    const stageOutputsJson = JSON.stringify(ctx);
    
    // Step 3: Validate JSON
    try {
      const parsed = JSON.parse(stageOutputsJson);
      const hasFU = parsed.stageOutputs?.some(o => Array.isArray(o.functionalUnits) && o.functionalUnits.length > 0);
      console.log(`[2] JSON校验: valid=${true}, hasFunctionalUnits=${hasFU}, size=${stageOutputsJson.length}B`);
    } catch (e) {
      console.error(`[2] JSON校验失败: ${e.message}`);
      results.push({ orAnchor: pilot.orAnchor, status: '失败', error: `JSON校验失败: ${e.message}` });
      continue;
    }
    
    // Step 4: Write to Redis
    await redis.hset(key, 'stageOutputsJson', stageOutputsJson);
    console.log(`[3] 已写入 stageOutputsJson`);
    
    // Step 5: Trigger feature generation
    // Read the updated snap (refresh from Redis)
    snap = await redis.hgetall(key);
    
    const genResult = await generateFeaturesForOrTriageRun(redis, snap, RULES_DIR);
    console.log(`[4] 特性生成: ok=${genResult.ok}, skipped=${genResult.skipped || false}, reason=${genResult.reason || 'N/A'}`);
    
    if (genResult.derived) {
      for (const d of genResult.derived) {
        console.log(`   → feat: ${d.featureId} / rule: ${d.ruleId}`);
      }
    }
    if (genResult.ruleFiles) {
      console.log(`   → rule files: ${genResult.ruleFiles.join(', ')}`);
    }
    
    // Step 6: Verify generated features
    const featuresRaw = await redis.get('workflow:features');
    const allFeatures = featuresRaw ? JSON.parse(featuresRaw) : [];
    
    const snapAfter = await redis.hgetall(key);
    let derivedIds = [];
    try {
      derivedIds = JSON.parse(snapAfter.derivedFeatureIds || '[]');
    } catch {}
    
    // Verify: generated feature names should NOT be OR anchor copies
    let namesOk = true;
    for (const fid of derivedIds) {
      const feat = allFeatures.find(f => f.id === fid);
      if (feat) {
        const isCopyOfOR = feat.name.includes(pilot.orAnchor) || feat.name.startsWith('OR-');
        const mark = isCopyOfOR ? '❌ 疑似抄OR标题' : '✅ 独立功能单元描述';
        console.log(`[5] 验证 ${fid}: "${feat.name}" → ${mark}`);
        if (isCopyOfOR) namesOk = false;
      }
    }
    
    const elapsed = Date.now() - t0;
    console.log(`⏱ 耗时: ${elapsed}ms`);
    
    results.push({
      orAnchor: pilot.orAnchor,
      status: genResult.ok ? '成功' : '失败',
      derivedFeatureIds: derivedIds,
      namesVerified: namesOk,
      elapsed: elapsed,
    });
  }
  
  console.log('\n\n=== 试点结果汇总 ===');
  for (const r of results) {
    console.log(`${r.orAnchor}: ${r.status}, features=${(r.derivedFeatureIds || []).length}, names=${r.namesVerified ? '✅' : '❌'}, ${r.elapsed}ms`);
  }
  
  await redis.quit();
}

main().catch(e => { console.error('[fatal]', e); process.exit(1); });
