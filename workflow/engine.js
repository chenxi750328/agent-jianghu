/**
 * MVP workflow engine: Redis Stream triggers → stage queue → OpenClaw dispatcher.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { dispatchStageWithRetries } from './dispatcher.js';
import { sendEscalationAlert } from './feishu_alert.js';
import * as status from './status.js';
import { mergeAndCommit, mergeStageOutputs, validatePatch } from './stage-commit.js';
import { recordScanCycleTick, resolveFeatureScanIntervalMs } from './baseline-data-pipeline.js';
import { recordScanCycleUtilizationProxy } from './utilization-saturation-dashboard.js';
import { BUDGET_FROZEN_KEY } from './token-audit.js';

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
      redis,
    },
    { maxRetries }
  );

  if (res.ok) {
    const summary = typeof res.summary === 'string' ? res.summary : '';
    const functionalUnits =
      Array.isArray(res.functionalUnits) && res.functionalUnits.length ? res.functionalUnits : undefined;
    const patchRow = {
      stage: stage.name,
      agent: stage.agent,
      summary,
      ...(functionalUnits ? { functionalUnits } : {}),
    };

    /** @type {Record<string, unknown>} */
    let nextContext;
    if (stage.action === 'design_breakdown') {
      const vr = validatePatch(patchRow);
      if (!vr.ok) {
        const err = new Error(String(vr.detail || vr.code));
        console.error('[engine] design_breakdown patch invalid', job.runId, vr.code, vr.detail);
        await status.updateStageProgress(job.runId, {
          state: 'failed',
          error: err.message,
        });
        const qr = Number(job.queueRetryCount ?? 0);
        if (qr < maxRetries) {
          await enqueueFirstStage(redis, queueKey, { ...job, queueRetryCount: qr + 1 });
          console.warn('[engine] re-queued invalid patch stage', job.runId, stage.name, qr + 1);
          return;
        }
        await redis.sadd(deadLetterKey, JSON.stringify(job));
        console.error('[engine] dead-letter invalid patch', job.runId, stage.name);
        return;
      }
      const priorRows = Array.isArray(job.context?.stageOutputs)
        ? /** @type {unknown[]} */ (job.context.stageOutputs).slice()
        : [];
      const mergedRows = mergeStageOutputs(priorRows, patchRow);
      nextContext = {
        ...(job.context && typeof job.context === 'object' ? { ...job.context } : {}),
        stageOutputs: mergedRows,
      };
      const verifyReadback = env('WORKFLOW_DESIGN_BREAKDOWN_VERIFY_READBACK', '') === '1';
      await mergeAndCommit(redis, job.runId, nextContext, patchRow, { verify: verifyReadback });
    } else {
      nextContext = appendStageOutput(job.context, patchRow);
    }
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

/**
 * 是否存在 OR/特性占用指针（与 status.initRun / updateStageProgress 一致）。
 * 用于空闲门控：queue 瞬时为 0 时仍可能有 stage 在执行。
 * @param {import('ioredis').Redis} redis
 */
async function scanEngineHasActiveRunPointers(redis) {
  let cur = '0';
  do {
    const reply = await redis.scan(cur, 'MATCH', 'workflow:or:*:activeRun', 'COUNT', '128');
    cur = String(reply[0]);
    const keys = reply[1];
    if (Array.isArray(keys) && keys.length) return true;
  } while (cur !== '0');
  cur = '0';
  do {
    const reply = await redis.scan(cur, 'MATCH', 'workflow:feat:*:activeRun', 'COUNT', '128');
    cur = String(reply[0]);
    const keys = reply[1];
    if (Array.isArray(keys) && keys.length) return true;
  } while (cur !== '0');
  return false;
}

async function scanFeaturesLoop(redis) {
  const featuresKey = 'workflow:features';
  const queueKey = env('WORKFLOW_STAGE_QUEUE', 'workflow:stage_queue');
  const wakeListKey = env('WORKFLOW_SCAN_FEATURES_WAKE_KEY', 'workflow:scan_features:wake');
  // 周期性扫描（默认 120s，与基线 pipeline 对齐；可调 WORKFLOW_FEATURE_SCAN_INTERVAL_MS）
  while (true) {
    // D0-3：queue 空且无活跃 OR/特性 run 时不再空转扫描；阻塞直到 stream 收到事件后 LPUSH 唤醒
    for (;;) {
      const qlen = Number(await redis.llen(queueKey).catch(() => -1));
      if (qlen !== 0) break;
      const busy = await scanEngineHasActiveRunPointers(redis);
      if (busy) break;
      console.log('[engine] scanFeaturesLoop idle (queue=0, no active OR/feature run); blocking until wake');
      // 勿用 brpop(..., 0)：与 HTTP/status 共用同一 Redis 连接时会占满连接，idle 时 /api/* 超时（P0-003）
      const wakeSec = Math.max(1, Number(env('WORKFLOW_SCAN_WAKE_BRPOP_SEC', '30')) || 30);
      try {
        const popped = await redis.brpop(wakeListKey, wakeSec);
        if (!popped) continue; /* 超时返回 null，让 event loop 处理 HTTP */
      } catch (e) {
        console.error('[engine] scanFeaturesLoop wake brpop', e.message);
        await new Promise((r) => setTimeout(r, 5000));
      }
    }
    let enqueuedThisCycle = 0;
    const MAX_PER_CYCLE = 3;
    /** @type {number} */
    const scanSleepMs = resolveFeatureScanIntervalMs();
    try {
      const frozen = await redis.get(BUDGET_FROZEN_KEY).catch(() => null);
      if (String(frozen || '').trim() === '1') {
        console.warn('[engine] scanFeaturesLoop skipped: system:budget:frozen=1');
        await new Promise((r) => setTimeout(r, scanSleepMs));
        continue;
      }
      const raw = await redis.get(featuresKey);
      if (!raw) {
        await new Promise((r) => setTimeout(r, scanSleepMs));
        continue;
      }
      let list;
      try {
        list = JSON.parse(raw);
      } catch {
        list = null;
      }
      if (!Array.isArray(list)) {
        await new Promise((r) => setTimeout(r, scanSleepMs));
        continue;
      }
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
        await redis.lpush(queueKey, JSON.stringify(job));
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
    try {
      await recordScanCycleTick(redis, { source: 'scanFeaturesLoop' });
    } catch (e2) {
      console.error('[engine] recordScanCycleTick', e2.message);
    }
    try {
      await recordScanCycleUtilizationProxy(redis, {
        enqueuedThisCycle,
        maxPerCycle: MAX_PER_CYCLE,
      });
    } catch (e3) {
      console.error('[engine] recordScanCycleUtilizationProxy', e3.message);
    }
    await new Promise((r) => setTimeout(r, scanSleepMs));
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

        let ingestedEntries = 0;
        for (const [, entries] of resp) {
          ingestedEntries += entries.length;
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
              const bindMeta = await status.initRun(runId, {
                workflowId: rule.id,
                name: rule.name || rule.id,
                currentStage: rule.stages[0].name,
                stageIndex: 0,
                triggerText: evt.text,
                source: evt.source,
                auto_execute: payload.auto_execute ?? payload.autoExecute,
                max_iterations: payload.max_iterations,
                allow_create_child_or: payload.allow_create_child_or ?? payload.allowCreateChildOr,
              });

              const fid = String(bindMeta.featureId || '').trim();
              const oa = String(bindMeta.orAnchor || '').trim();
              const tr = String(bindMeta.traceId || '').trim();
              const correlationPrimaryKey = fid ? 'featureId' : oa ? 'orAnchor' : tr ? 'traceId' : 'runId';
              /** @type {Record<string, unknown>} */
              const jobContext = {
                triggerEvent: evt,
                runId,
                correlationPrimaryKey,
              };
              if (fid) jobContext.featureId = fid;
              if (oa) jobContext.orAnchor = oa;
              if (tr) jobContext.traceId = tr;

              if (bindMeta.enqueueFirstStage) {
                await enqueueFirstStage(redis, queueKey, {
                  runId,
                  workflowId: rule.id,
                  workflowName: rule.name || rule.id,
                  stageIndex: 0,
                  stages: rule.stages,
                  context: jobContext,
                  escalation: rule.escalation || {},
                });
                console.log('[engine] started workflow', rule.id, 'run', runId);
              } else {
                console.log('[engine] registered workflow (draft, no queue)', rule.id, 'run', runId);
              }
            }

            await redis.xack(streamKey, group, id);
          }
        }
        if (ingestedEntries > 0) {
          const wakeListKey = env('WORKFLOW_SCAN_FEATURES_WAKE_KEY', 'workflow:scan_features:wake');
          await redis.lpush(wakeListKey, '1').catch(() => {});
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
