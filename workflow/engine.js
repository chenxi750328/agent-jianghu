/**
 * MVP workflow engine: Redis Stream triggers → stage queue → OpenClaw dispatcher.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { dispatchStageWithRetries } from './dispatcher.js';
import { sendEscalationAlert } from './feishu_alert.js';
import * as status from './status.js';

function env(name, fallback) {
  const v = process.env[name];
  return v === undefined || v === '' ? fallback : v;
}

function fieldsToObject(fields) {
  const o = {};
  if (!fields || !fields.length) return o;
  for (let i = 0; i < fields.length; i += 2) {
    o[String(fields[i])] = String(fields[i + 1] ?? '');
  }
  return o;
}

export async function loadRules(rulesDir) {
  const names = await fs.readdir(rulesDir);
  const rules = [];
  for (const n of names) {
    if (!n.endsWith('.json')) continue;
    const raw = await fs.readFile(path.join(rulesDir, n), 'utf8');
    rules.push(JSON.parse(raw));
  }
  return rules;
}

function compileMatcher(rule) {
  const src = rule.trigger?.source;
  const pat = rule.trigger?.pattern || '';
  let re;
  try {
    re = new RegExp(pat);
  } catch (e) {
    console.error('[engine] invalid regex in rule', rule.id, e.message);
    return null;
  }
  return (evt) => evt.source === src && re.test(evt.text || '');
}

async function ensureGroup(redis, streamKey, group) {
  try {
    await redis.xgroup('CREATE', streamKey, group, '0', 'MKSTREAM');
    console.log('[engine] created consumer group', group, 'on', streamKey);
  } catch (e) {
    if (!String(e.message || e).includes('BUSYGROUP')) throw e;
  }
}

async function enqueueFirstStage(redis, queueKey, payload) {
  await redis.lpush(queueKey, JSON.stringify(payload));
}

/**
 * 将本阶段产出追加进 job.context，供下游 stage 通过 context.stageOutputs 阅读。
 * @param {Record<string, unknown>} [context]
 * @param {{ stage: string, agent: string, summary?: string, functionalUnits?: unknown[] }} entry
 */
export function appendStageOutput(context, entry) {
  const base =
    context && typeof context === 'object' ? /** @type {Record<string, unknown>} */ ({ ...context }) : {};
  const prev = Array.isArray(base.stageOutputs)
    ? /** @type {unknown[]} */ (base.stageOutputs).slice()
    : [];
  const row = {
    stage: String(entry.stage),
    agent: String(entry.agent),
    summary: typeof entry.summary === 'string' ? entry.summary : String(entry.summary ?? ''),
  };
  if (Array.isArray(entry.functionalUnits) && entry.functionalUnits.length) {
    /** @type {Record<string, unknown>} */ (row).functionalUnits = entry.functionalUnits.slice();
  }
  prev.push(row);
  base.stageOutputs = prev;
  return base;
}

async function processStageJob(redis, queueKey, deadLetterKey, job) {
  const stages = job.stages || [];
  const idx = Number(job.stageIndex || 0);
  const stage = stages[idx];
  if (!stage) {
    console.warn('[engine] empty stage index', job.runId, idx);
    return;
  }

  const esc = job.escalation || {};
  const maxRetries = Number(esc.max_retries ?? 3);
  const timeoutSeconds = Number(esc.timeout_seconds ?? 300);

  await status.updateStageProgress(job.runId, {
    currentStage: stage.name,
    stageIndex: String(idx),
    state: 'running',
    error: '',
  });

  const res = await dispatchStageWithRetries(
    {
      workflowId: job.workflowId,
      stageName: stage.name,
      agentId: stage.agent,
      action: stage.action,
      context: job.context || {},
      timeoutSeconds,
      runId: job.runId,
    },
    { maxRetries }
  );

  if (res.ok) {
    const summary = typeof res.summary === 'string' ? res.summary : '';
    const functionalUnits =
      Array.isArray(res.functionalUnits) && res.functionalUnits.length ? res.functionalUnits : undefined;
    const nextContext = appendStageOutput(job.context, {
      stage: stage.name,
      agent: stage.agent,
      summary,
      ...(functionalUnits ? { functionalUnits } : {}),
    });
    const next = idx + 1;
      if (next < stages.length) {
      const nextJob = { ...job, stageIndex: next, queueRetryCount: 0, context: nextContext };
      await enqueueFirstStage(redis, queueKey, nextJob);
    } else {
      await status.persistRunStageContext(redis, job.runId, nextContext);
      await status.updateStageProgress(job.runId, {
        state: 'completed',
        currentStage: '(done)',
        stageIndex: String(next),
      });
      // 回写 feature status 到 workflow:features 看板
      const fid = job.context?.featureId;
      if (fid) {
        try {
          const raw = await redis.get('workflow:features');
          if (raw) {
            const list = JSON.parse(raw);
            const synced = Array.isArray(list)
              ? list.map((f) => (f && typeof f === 'object' && (f.id === fid || f.featureId === fid)
                  ? { ...f, status: '已完成', updatedAt: Date.now() } : f))
              : list;
            await redis.set('workflow:features', JSON.stringify(synced));
            console.log('[engine] synced feature', fid, '→ 已完成');
          }
        } catch (e) {
          console.error('[engine] sync failed', fid, e.message);
        }
      }
    }
    return;
  }

  const err = res.error;
  console.error('[engine] stage failed', job.workflowId, stage.name, err.message);

  await status.updateStageProgress(job.runId, {
    state: 'failed',
    error: err.message,
  });

  const qr = Number(job.queueRetryCount ?? 0);
  if (qr < maxRetries) {
    await enqueueFirstStage(redis, queueKey, { ...job, queueRetryCount: qr + 1 });
    console.warn('[engine] re-queued failed stage', job.runId, stage.name, qr + 1);
    return;
  }
  await redis.sadd(deadLetterKey, JSON.stringify(job));
  console.error('[engine] dead-letter stage', job.runId, stage.name);

  if (esc.alert_to === 'feishu' || process.env.FEISHU_WEBHOOK_URL) {
    try {
      await sendEscalationAlert({
        workflowName: job.workflowName || job.workflowId,
        workflowId: job.workflowId,
        stageName: stage.name,
        error: err,
      });
    } catch (alertErr) {
      console.error('[engine] feishu alert failed', alertErr.message);
    }
  }
}

async function scanFeaturesLoop(redis) {
  const featuresKey = 'workflow:features';
  // 每 60s 扫描（首轮立即执行，与 stream/queue 并行）
  while (true) {
    try {
      const raw = await redis.get(featuresKey);
      if (!raw) {
        await new Promise((r) => setTimeout(r, 60000));
        continue;
      }
      let list;
      try {
        list = JSON.parse(raw);
      } catch {
        list = null;
      }
      if (!Array.isArray(list)) {
        await new Promise((r) => setTimeout(r, 60000));
        continue;
      }
      let enqueuedThisCycle = 0;
      const MAX_PER_CYCLE = 3;
      for (const row of list) {
        if (!row || typeof row !== 'object') continue;
        if (row.archived === true) continue;
        const st = String(row.status ?? row['状态'] ?? '');
        const featureId = String(row.id ?? row.featureId ?? '').trim();
        if (!featureId) continue;
        // 「规划中」且尚未入队（与 /api/features 同源：Redis workflow:features 数组）
        if (st !== '规划中' && st !== 'planning') continue;
        const enqueued = await redis.get(`workflow:feature:enqueued:${featureId}`);
        if (enqueued) continue;
        const job = {
          runId: `feature-scan-${featureId}`,
          workflowId: 'feature-auto-advance',
          workflowName: `Auto Advance ${featureId}`,
          stageIndex: 0,
          stages: [
            { name: '设计拆解', agent: 'cursor-agent', action: 'spawn' },
            { name: '代码生成', agent: 'cursor-agent', action: 'spawn' },
            { name: '特性派生', agent: 'claude-agent', action: 'spawn' },
          ],
          context: { featureId, source: 'scanFeaturesLoop' },
          escalation: { max_retries: 3, timeout_seconds: 600 },
        };
        await redis.lpush('workflow:stage_queue', JSON.stringify(job));
        await redis.set(`workflow:feature:enqueued:${featureId}`, '1');
        console.log(`[engine] auto-advanced feature ${featureId} into pipeline`);
        enqueuedThisCycle++;
        if (enqueuedThisCycle >= MAX_PER_CYCLE) {
          console.log(`[engine] scan batch limit reached (${MAX_PER_CYCLE}/cycle)`);
          break;
        }
      }
    } catch (e) {
      console.error('[engine] scanFeaturesLoop error', e.message);
    }
    await new Promise((r) => setTimeout(r, 60000));
  }
}

export async function startEngine({ redis, rules }) {
  const streamKey = env('WORKFLOW_STREAM_KEY', 'jianghu:workflow:events');
  const group = env('WORKFLOW_GROUP_NAME', 'workflow-engine');
  const consumer = env('WORKFLOW_CONSUMER_NAME', `workflow-${process.pid}`);
  const queueKey = env('WORKFLOW_STAGE_QUEUE', 'workflow:stage_queue');
  const deadLetterKey = env('WORKFLOW_STAGE_DEAD_LETTER', 'workflow:stage_dead_letter');

  const matchers = rules.flatMap((r) => {
    const match = compileMatcher(r);
    return match ? [{ rule: r, match }] : [];
  });
  await ensureGroup(redis, streamKey, group);

  // 独立连接：避免 BRPOP(0) 和 XREADGROUP BLOCK 互斥
  const streamRedis = redis.duplicate();
  const queueRedis = redis.duplicate();

  async function queueLoop() {
    while (true) {
      const popped = await queueRedis.brpop(queueKey, 0);
      const [, raw] = popped;
      let job;
      try {
        job = JSON.parse(raw);
      } catch (e) {
        console.error('[engine] bad queue payload', e.message);
        continue;
      }
      try {
        await processStageJob(redis, queueKey, deadLetterKey, job);
      } catch (e) {
        console.error('[engine] queue processor error', e);
      }
    }
  }

  async function streamLoop() {
    while (true) {
      try {
        const resp = await streamRedis.xreadgroup(
          'GROUP',
          group,
          consumer,
          'BLOCK',
          '5000',
          'STREAMS',
          streamKey,
          '>'
        );

        if (!resp) continue;

        for (const [, entries] of resp) {
          for (const [id, fields] of entries) {
            const msg = fieldsToObject(fields);
            let payload = {};
            try {
              payload = msg.payload ? JSON.parse(msg.payload) : {};
            } catch {
              payload = {};
            }
            const evt = {
              source: msg.source || payload.source || '',
              text: msg.text || msg.message || payload.text || payload.message || '',
              raw: msg,
            };

            for (const { rule, match } of matchers) {
              if (!rule.stages?.length) continue;
              if (!match(evt)) continue;

              const runId = randomUUID();
              await status.initRun(runId, {
                workflowId: rule.id,
                name: rule.name || rule.id,
                currentStage: rule.stages[0].name,
                stageIndex: 0,
              });

              await enqueueFirstStage(redis, queueKey, {
                runId,
                workflowId: rule.id,
                workflowName: rule.name || rule.id,
                stageIndex: 0,
                stages: rule.stages,
                context: { triggerEvent: evt },
                escalation: rule.escalation || {},
              });

              console.log('[engine] started workflow', rule.id, 'run', runId);
            }

            await redis.xack(streamKey, group, id);
          }
        }
      } catch (e) {
        console.error('[engine] stream loop error', e);
        await new Promise((r) => setTimeout(r, 1000));
      }
    }
  }

  console.log('[engine] listening stream=', streamKey, 'queue=', queueKey, 'consumer=', consumer);
  scanFeaturesLoop(redis); // 不 await，fire-and-forget
  await Promise.all([streamLoop(), queueLoop()]);
}
