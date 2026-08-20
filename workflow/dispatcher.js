/**
 * Execute a workflow stage by spawning an OpenClaw sub-agent session.
 */
import fetch from 'node-fetch';
import {
  extractJsonFenceFeatureUnits,
  isOrTriageFeatureSourceWorkflow,
  stripLastJsonFenceBlock,
} from './feature-generator.js';
import {
  isAgentActive,
  recordAgCalllog,
} from './idle-model-recycler.js';

/** 完整 POST 地址（与 bridge.js `/spawn` 对齐）；可用 OPENCLAW_API_URL 覆盖。 */
const DEFAULT_SPAWN_URL = 'http://127.0.0.1:19802/spawn';

/** Linux `exec` / 长 argv 触发的 E2BIG：限制经 bridge 传到 `openclaw` 的 task 串大小（UTF-8 字节）。 */
const SPAWN_TASK_MAX_UTF8_BYTES = 50 * 1024;

function utf8ByteLength(s) {
  return Buffer.byteLength(s, 'utf8');
}

/** 与 status.js `runKey(runId)` 段落清洗一致，避免 Redis key 说明被注入换行。 */
function sanitizeRunIdSegment(runId, maxLen = 120) {
  let x = String(runId || '').trim();
  x = x.replace(/[\r\n\0]/g, '');
  x = x.replace(/[^a-zA-Z0-9_.:-]/g, '_');
  return x.slice(0, maxLen);
}

function truncateUtf8ByBytes(str, maxBytes) {
  const s = String(str ?? '');
  if (utf8ByteLength(s) <= maxBytes) return s;
  let low = 0;
  let high = s.length;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    if (utf8ByteLength(s.slice(0, mid)) <= maxBytes) low = mid;
    else high = mid - 1;
  }
  return s.slice(0, Math.max(0, low));
}

/**
 * 当 task 超限：保留标识字段，`stageOutputs` 改为 Redis 指针或单行摘要缩写。
 * runId 来自 payload.runId / context.runId（与 `workflow:run:{runId}:status` / `stageOutputsJson` 对齐）。
 *
 * @param {Record<string, unknown>} rawCtx
 * @param {{
 *   runId?: string;
 *   stageName?: string;
 *   workflowId?: string;
 *   triggerSlice: number;
 *   summarySlice: number;
 *   includeFunctionalUnits: boolean;
 * }} tighten
 */
export function shrinkContextForSpawnPayload(rawCtx, tighten) {
  const ctx =
    rawCtx && typeof rawCtx === 'object' ? /** @type {Record<string, unknown>} */ ({ ...rawCtx }) : {};
  const runIdGuess = String(tighten.runId || ctx.runId || '').trim();
  const idSeg = sanitizeRunIdSegment(runIdGuess, 120);
  const redisHashKey = idSeg ? `workflow:run:${idSeg}:status` : '';

  /** @type {Record<string, unknown>} */
  const out = {};

  if (runIdGuess) out.runId = runIdGuess;
  if (tighten.workflowId != null && tighten.workflowId !== '') out.workflowId = tighten.workflowId;
  out.stageKey = tighten.stageName;

  const copyPrimitives = ['featureId', 'orAnchor', 'stageIndex'];
  for (const k of copyPrimitives) {
    const v = ctx[k];
    if (v === undefined || v === null) continue;
    if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') out[k] = v;
  }

  if (ctx.triggerEvent && typeof ctx.triggerEvent === 'object') {
    const te = ctx.triggerEvent;
    /** @type {Record<string, unknown>} */
    const evt = {};
    for (const [k, v] of Object.entries(te)) {
      if (k === 'text' || k === 'message') {
        const raw = typeof v === 'string' ? v : v == null ? '' : JSON.stringify(v);
        evt[k] =
          tighten.triggerSlice <= 0
            ? ''
            : truncateUtf8ByBytes(raw, tighten.triggerSlice) +
              (utf8ByteLength(raw) > tighten.triggerSlice
                ? `\n...[truncated text ${utf8ByteLength(raw)} utf8 bytes]`
                : '');
      } else if (typeof v === 'string') {
        evt[k] = truncateUtf8ByBytes(v, Math.min(tighten.triggerSlice, 4000));
      } else if (v !== null && typeof v === 'object') {
        const ser = truncateUtf8ByBytes(JSON.stringify(v), Math.min(tighten.triggerSlice, 4000));
        evt[k === 'raw' ? '_raw_truncated_json' : k] =
          utf8ByteLength(JSON.stringify(v)) > Math.min(tighten.triggerSlice, 4000) ? `${ser}…` : ser;
      } else {
        evt[k] = v;
      }
    }
    out.triggerEvent = evt;
  }

  if (!Array.isArray(ctx.stageOutputs)) {
    if (ctx.stageOutputs !== undefined) out.stageOutputs = ctx.stageOutputs;
    return out;
  }

  if (redisHashKey && runIdGuess) {
    out.stageOutputs = {
      __refRedis: true,
      runId: runIdGuess,
      redisHashKey,
      hashField: 'stageOutputsJson',
      note:
        'Full prior summaries are stored in Redis hash field stageOutputsJson; after JSON.parse, use `.stageOutputs` if present.',
    };
    return out;
  }

  /** @type {unknown[]} */
  const rows = [];
  for (const row of ctx.stageOutputs) {
    if (!row || typeof row !== 'object') continue;
    const r = /** @type {Record<string, unknown>} */ (row);
    const summary =
      typeof r.summary === 'string' ? r.summary : r.summary != null ? String(r.summary) : '';
    const fromFence = extractJsonFenceFeatureUnits(summary);
    const summaryForTrunc = fromFence.length ? stripLastJsonFenceBlock(summary) : summary;
    const mergedUnits =
      Array.isArray(r.functionalUnits) && r.functionalUnits.length ? r.functionalUnits : fromFence;
    const cap =
      tighten.summarySlice <= 0
        ? '[omitted: spawn payload budget]'
        : truncateUtf8ByBytes(summaryForTrunc, tighten.summarySlice) +
          (utf8ByteLength(summaryForTrunc) > tighten.summarySlice
            ? `\n...[trunc ${utf8ByteLength(summaryForTrunc)}B]`
            : '');
    /** @type {Record<string, unknown>} */
    const item = {
      stage: String(r.stage ?? ''),
      agent: String(r.agent ?? ''),
      summary: cap,
    };
    if (tighten.includeFunctionalUnits && Array.isArray(mergedUnits) && mergedUnits.length) {
      item.functionalUnits = mergedUnits;
    }
    rows.push(item);
  }
  out.stageOutputs = rows;
  return out;
}

/**
 * 极限降级：spawn task 仍超上限时，至少保留 run 标识与各阶段 functionalUnits（若有），避免 OR→featureId 链全断。
 * @param {Record<string, unknown>} rawCtx
 * @param {{ runId?: string; workflowId?: string; stageName?: string }} ids
 */
function shrinkContextEmergencyFunctionalUnitsOnly(rawCtx, ids) {
  const ctx =
    rawCtx && typeof rawCtx === 'object' ? /** @type {Record<string, unknown>} */ ({ ...rawCtx }) : {};
  /** @type {Record<string, unknown>} */
  const out = {};
  const runIdGuess = String(ids.runId || ctx.runId || '').trim();
  if (runIdGuess) out.runId = runIdGuess;
  if (ids.workflowId != null && ids.workflowId !== '') out.workflowId = ids.workflowId;
  out.stageKey = ids.stageName;
  const copyPrimitives = ['featureId', 'orAnchor', 'stageIndex'];
  for (const k of copyPrimitives) {
    const v = ctx[k];
    if (v === undefined || v === null) continue;
    if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') out[k] = v;
  }
  if (!Array.isArray(ctx.stageOutputs)) {
    if (ctx.stageOutputs !== undefined) out.stageOutputs = ctx.stageOutputs;
    return out;
  }
  /** @type {unknown[]} */
  const rows = [];
  for (const row of ctx.stageOutputs) {
    if (!row || typeof row !== 'object') continue;
    const r = /** @type {Record<string, unknown>} */ (row);
    const summary = typeof r.summary === 'string' ? r.summary : r.summary != null ? String(r.summary) : '';
    const fromFence = extractJsonFenceFeatureUnits(summary);
    const merged =
      Array.isArray(r.functionalUnits) && r.functionalUnits.length ? r.functionalUnits : fromFence;
    if (!Array.isArray(merged) || !merged.length) continue;
    rows.push({
      stage: String(r.stage ?? ''),
      agent: String(r.agent ?? ''),
      summary: '[omitted: emergency spawn payload — functionalUnits preserved]',
      functionalUnits: merged,
    });
  }
  out.stageOutputs = rows;
  return out;
}

/** @internal */
export function buildSpawnTaskString({
  workflowId,
  stageName,
  action,
  compactContext,
  orAppend = '',
}) {
  const lines = [
    `[workflow:${workflowId}] stage="${stageName}" stageKey="${stageName}" action="${action}"`,
    `context: ${JSON.stringify(compactContext)}`,
  ];
  return lines.join('\n') + (orAppend ? `\n\n${orAppend}` : '');
}

/** 将 task（含可选 OR 段落）压到上限以下；不改变 HTTP body 字段与 bridge 语义。 */
function constrainSpawnTaskSize(baseParams, orAppendSuffix) {
  const { workflowId, stageName, action, rawContext, runId: topRunId } = baseParams;
  /** 各层仅收紧 trigger/summary；functionalUnits 必须始终随 stageOutputs 透传，否则下游 featureId 链断裂。 */
  const tiers = [
    { triggerSlice: 12_288, summarySlice: 8192, includeFunctionalUnits: true },
    { triggerSlice: 6144, summarySlice: 4096, includeFunctionalUnits: true },
    { triggerSlice: 2048, summarySlice: 2000, includeFunctionalUnits: true },
    { triggerSlice: 1024, summarySlice: 800, includeFunctionalUnits: true },
    { triggerSlice: 512, summarySlice: 400, includeFunctionalUnits: true },
    { triggerSlice: 256, summarySlice: 200, includeFunctionalUnits: true },
    { triggerSlice: 128, summarySlice: 120, includeFunctionalUnits: true },
    { triggerSlice: 0, summarySlice: 0, includeFunctionalUnits: true },
  ];

  let task = buildSpawnTaskString({
    workflowId,
    stageName,
    action,
    compactContext: rawContext && typeof rawContext === 'object' ? rawContext : {},
    orAppend: orAppendSuffix,
  });
  if (utf8ByteLength(task) <= SPAWN_TASK_MAX_UTF8_BYTES) return task;

  for (const tier of tiers) {
    task = buildSpawnTaskString({
      workflowId,
      stageName,
      action,
      compactContext: shrinkContextForSpawnPayload(rawContext || {}, {
        runId: topRunId,
        stageName,
        workflowId,
        triggerSlice: tier.triggerSlice,
        summarySlice: tier.summarySlice,
        includeFunctionalUnits: tier.includeFunctionalUnits,
      }),
      orAppend: orAppendSuffix,
    });
    if (utf8ByteLength(task) <= SPAWN_TASK_MAX_UTF8_BYTES) return task;

    task = buildSpawnTaskString({
      workflowId,
      stageName,
      action,
      compactContext: shrinkContextForSpawnPayload(rawContext || {}, {
        runId: topRunId,
        stageName,
        workflowId,
        triggerSlice: tier.triggerSlice,
        summarySlice: tier.summarySlice,
        includeFunctionalUnits: tier.includeFunctionalUnits,
      }),
      orAppend: truncateUtf8ByBytes(orAppendSuffix, Math.max(0, 4000)),
    });
    if (utf8ByteLength(task) <= SPAWN_TASK_MAX_UTF8_BYTES) return task;
  }

  const emergencyCtx = shrinkContextEmergencyFunctionalUnitsOnly(rawContext || {}, {
    runId: topRunId,
    workflowId,
    stageName,
  });
  let emergencyTask = buildSpawnTaskString({
    workflowId,
    stageName,
    action,
    compactContext: emergencyCtx,
    orAppend: '',
  });
  if (utf8ByteLength(emergencyTask) > SPAWN_TASK_MAX_UTF8_BYTES) {
    emergencyTask = buildSpawnTaskString({
      workflowId,
      stageName,
      action,
      compactContext: shrinkContextEmergencyFunctionalUnitsOnly(rawContext || {}, {
        runId: topRunId,
        workflowId,
        stageName,
      }),
      orAppend: truncateUtf8ByBytes(orAppendSuffix, Math.max(0, 2000)),
    });
  }
  if (utf8ByteLength(emergencyTask) <= SPAWN_TASK_MAX_UTF8_BYTES) return emergencyTask;

  const emergency = truncateUtf8ByBytes(
    `[workflow:${workflowId}] stage="${stageName}" action="${action}"`,
    SPAWN_TASK_MAX_UTF8_BYTES - 64,
  );
  return `${emergency}\ncontext:{}\n[spawn task truncated: original exceeded ${SPAWN_TASK_MAX_UTF8_BYTES} utf8 bytes]`;
}

/** OR 三联审：要求 AG 在 summary 末尾输出 `functionalUnits`，与 feature-generator.js / bridge 解析一致。 */
function orTriageFunctionalUnitsPromptAppend() {
  const f = '```';
  return [
    '## 额外输出要求',
    '在完成本阶段总结叙述之后，于 **总结正文的最末尾** 追加恰好一段可被程序解析的 JSON fenced 代码块（语言标签使用 json）；',
    '请勿输出多段并列的同类 JSON fenced 块。块内须为单个对象，且顶层键名为 `functionalUnits`，值为数组。',
    `${f}json`,
    '{',
    '  "functionalUnits": [',
    '    {',
    '      "name": "独立功能单元名称",',
    '      "inputs": "输入条件",',
    '      "outputs": "输出定义",',
    '      "acceptance": "验收标准"',
    '    }',
    '  ]',
    '}',
    f,
    '请将上述占位替换为与本阶段相符的条目；每项须含 name、inputs、outputs、acceptance 四字段。若无独立功能单元可拆解，输出 `"functionalUnits": []`。',
  ].join('\n');
}

export async function dispatchStage(
  {
    workflowId,
    stageName,
    agentId,
    action,
    context = {},
    timeoutSeconds = 120,
    /** @type {string|undefined} optional：供超大 context 时用 Redis stageOutputsJson 回溯 */
    runId,
    /** @type {import('ioredis').Redis|undefined} optional：供 calllog 埋点 + active 过滤使用 */
    redis,
  },
  fetchImpl = fetch
) {
  // DT-59-04: 过滤 active=false 的 AG（有 redis 时才检查，无 redis 则跳过不阻塞）
  if (redis && agentId) {
    const active = await isAgentActive(redis, agentId).catch(() => true);
    if (!active) {
      console.warn(`[dispatcher] agentId=${agentId} is inactive (active=false), skipping dispatch — fallback needed`);
      return { ok: false, error: new Error(`agent ${agentId} is inactive (recycled); no fallback configured`) };
    }
  }

  const url = (process.env.OPENCLAW_API_URL || DEFAULT_SPAWN_URL).replace(/\/$/, '');

  const orAppend =
    isOrTriageFeatureSourceWorkflow(workflowId) &&
    (stageName === '需求分析' || stageName === '设计拆解' || stageName === '方案评审')
      ? orTriageFunctionalUnitsPromptAppend()
      : '';

  const task = constrainSpawnTaskSize(
    { workflowId, stageName, action, rawContext: context, runId },
    orAppend,
  );

  // taskName must match [a-z][a-z0-9_]* (max 64 chars)
  const safeName = `wf_${workflowId}_${stageName}`.replace(/[^a-z0-9_]/gi,'_').toLowerCase().slice(0,64);
  const orAnchor =
    context && typeof context === 'object' && typeof context.orAnchor === 'string'
      ? String(context.orAnchor).trim()
      : '';
  const body = {
    agentId,
    task,
    taskName: safeName,
    ...(runId ? { runId: String(runId) } : {}),
    ...(stageName ? { stageName: String(stageName) } : {}),
    ...(orAnchor ? { orAnchor } : {}),
  };

  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), Math.max(1, timeoutSeconds) * 1000);

  try {
    const res = await fetchImpl(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: ctrl.signal,
    });

    const text = await res.text().catch(() => '');
    let json = null;
    try {
      json = text ? JSON.parse(text) : null;
    } catch {
      /* ignore */
    }

    if (!res.ok) {
      const code =
        json && typeof json === 'object' && typeof json.code === 'string' ? json.code : '';
      const isBudget = code === 'budget_block' || code === 'budget_freeze';
      const detail =
        isBudget && json && typeof json === 'object' && typeof json.message === 'string'
          ? json.message
          : text.slice(0, 800);
      throw new Error(
        isBudget ? `[${code}] ${detail}` : `OpenClaw spawn failed HTTP ${res.status}: ${detail}`
      );
    }
    if (!json || json.status !== 'accepted') {
      throw new Error(`OpenClaw spawn not accepted: ${text.slice(0, 800)}`);
    }

    const summary =
      json && typeof json === 'object' && typeof json.stageSummary === 'string'
        ? json.stageSummary
        : '';
    const functionalUnits =
      json &&
      typeof json === 'object' &&
      Array.isArray(json.functionalUnits) &&
      json.functionalUnits.length
        ? json.functionalUnits
        : undefined;

    // DT-59-01: 派发成功后写入 calllog
    if (redis && agentId) {
      recordAgCalllog(redis, agentId).catch((e) =>
        console.warn(`[dispatcher] calllog error: ${e.message}`)
      );
    }

    return {
      ok: true,
      status: res.status,
      json,
      raw: text,
      summary,
      ...(functionalUnits ? { functionalUnits } : {}),
    };
  } catch (e) {
    const msg = e.name === 'AbortError' ? `timeout after ${timeoutSeconds}s` : e.message;
    return { ok: false, error: new Error(msg) };
  } finally {
    clearTimeout(t);
  }
}

export async function dispatchStageWithRetries(payload, opts = {}) {
  const maxRetries = Math.max(0, Number(opts.maxRetries ?? 0));
  let attempt = 0;
  let lastErr = null;

  while (attempt <= maxRetries) {
    const r = await dispatchStage(payload, opts.fetchImpl);
    if (r.ok) return r;
    lastErr = r.error;
    const msg = String(lastErr?.message || '');
    if (msg.includes('[budget_block]') || msg.includes('[budget_freeze]')) {
      return { ok: false, error: lastErr };
    }
    attempt += 1;
    if (attempt <= maxRetries) {
      const backoff = Math.min(5000, 250 * 2 ** (attempt - 1));
      console.warn(
        `[dispatcher] retry ${attempt}/${maxRetries} for ${payload.workflowId}/${payload.stageName} in ${backoff}ms:`,
        lastErr.message
      );
      await new Promise((resolve) => setTimeout(resolve, backoff));
    }
  }

  return { ok: false, error: lastErr || new Error('unknown dispatch failure') };
}
