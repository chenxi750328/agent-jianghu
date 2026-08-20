/**
 * OR 三联审（fallback `or_triage` 或由 Stream 匹配到的磁盘规则 `or_derived_*`，阶段模板相同）完成后：
 * **仅**依据「需求分析 / 设计拆解 / 方案评审」阶段的 stageOutputs 做需求分解，
 * 写入 workflow:features、rules/*.json，并把关联写回 run。
 *
 * 各阶段 `stageOutputs` 条目可带 `functionalUnits` 数组（由 bridge 从 summary 中 fenced JSON 预解析并随 HTTP 回传，engine 写入 context），
 * `collectFeatureUnitsFromStageOutputs` 会**优先**消费该字段，避免仅依赖 bullet 正则。
 * Agents 若在 summary 中输出如下 JSON fenced 数组，可被稳定解析：
 * ```json
 * [
 *   { "name":"登录 API", "inputs":"...", "outputs":"...", "acceptance":"..." }
 * ]
 * ```
 * 也可用 `functionalUnits` 包装对象。
 */

import fs from 'node:fs/promises';
import path from 'node:path';
import { hydrateStageOutputsJson } from './stage-outputs-hydrate.js';
import { emitWorkflowTraceV1 } from './workflow-trace-log.js';

const FEATURES_KEY = 'workflow:features';
const FEATURE_COUNTER_KEY = 'workflow:feature_counter';
/** 与 `feat-12` JSON 特性的数字序号同源：用于回填 counter，避免出现「counter 偏小 → INCR 与既有 id 撞号」的双对象同 id */
const FEATURE_ID_SERIAL_RE = /^feat-(\d+)$/iu;
/** 与并发完成 OR 生成时的乐观锁重试次数（避免后一次 SET 覆盖先一次已合并的数组） */
const FEATURES_MERGE_MAX_RETRIES = 16;

/**
 * 从 Redis `workflow:features` JSON 数组中解析现有 `feat-{n}` 的最大序号。
 * @param {unknown[]} list
 * @returns {number}
 */
export function maxFeatSerialInFeatureList(list) {
  let m = 0;
  if (!Array.isArray(list)) return m;
  for (const row of list) {
    if (!row || typeof row !== 'object') continue;
    const id = String(/** @type {{ id?: unknown }} */ (row).id ?? '').trim();
    const mm = FEATURE_ID_SERIAL_RE.exec(id);
    if (mm) m = Math.max(m, Number(mm[1]));
  }
  return m;
}

/**
 * 若 `workflow:feature_counter` 落后于 `workflow:features` 中已分配的 feat 序号，
 * 将 counter **至少提升到**现有最大序号，保证后续 `INCR` 不产生 id  collision。
 *
 * （事故例：bulk 回填过 feat-51 后计数器仍为 42，下一轮 OR 衍生从 feat-43 起号撞上 feat-47~51。）
 *
 * @param {import('ioredis').default} redis
 * @param {{ featuresKey?: string, counterKey?: string }} [opts]
 */
export async function bumpFeatureCounterIfBehind(redis, opts = {}) {
  if (!redis) return { ok: false, reason: 'no redis' };
  const fk = opts.featuresKey ?? FEATURES_KEY;
  const ck = opts.counterKey ?? FEATURE_COUNTER_KEY;
  let parsed = [];
  const fraw = await redis.get(fk);
  if (fraw != null && fraw !== '') {
    try {
      const s = typeof fraw === 'string' ? fraw : fraw.toString('utf8');
      const p = JSON.parse(s);
      parsed = Array.isArray(p) ? p : [];
    } catch {
      return { ok: false, reason: 'corrupt_existing_features' };
    }
  }
  const floor = maxFeatSerialInFeatureList(parsed);
  if (!floor) return { ok: true, skipped: true, floor: 0 };
  const prevRaw = await redis.get(ck);
  const prev = Number(prevRaw || 0) || 0;
  if (floor <= prev) return { ok: true, skipped: true, floor, counter: prev };
  await redis.set(ck, String(floor));
  return { ok: true, bumped: true, floor, prev };
}

/**
 * 在 `key` 上原子地「读 JSON 数组 → 追加 newItems → SET 回写」。
 * 使用 WATCH/MULTI/EXEC；冲突时重试。与 GET /api/features 一致：值须为 JSON 数组。
 *
 * @param {import('ioredis').default} redis
 * @param {string} key
 * @param {unknown[]} newItems
 * @param {{ maxRetries?: number }} [opts]
 * @returns {Promise<{ ok: true, merged: unknown[] } | { ok: false, reason: string }>}
 */
export async function mergeAppendFeaturesList(redis, key, newItems, opts = {}) {
  const maxRetries = opts.maxRetries ?? FEATURES_MERGE_MAX_RETRIES;
  if (!redis || !key) return { ok: false, reason: 'bad args' };
  const toAdd = Array.isArray(newItems) ? newItems : [];
  if (!toAdd.length) return { ok: true, merged: [] };

  for (let attempt = 0; attempt < maxRetries; attempt++) {
    await redis.watch(key);
    let arr = [];
    const fraw = await redis.get(key);
    if (fraw != null && fraw !== '') {
      let p;
      try {
        const s = typeof fraw === 'string' ? fraw : fraw.toString('utf8');
        p = JSON.parse(s);
      } catch {
        await redis.unwatch();
        return { ok: false, reason: 'corrupt_existing_features' };
      }
      if (!Array.isArray(p)) {
        await redis.unwatch();
        return { ok: false, reason: 'features_not_array' };
      }
      arr = p;
    }
    const merged = [...arr, ...toAdd];
    const tx = redis.multi().set(key, JSON.stringify(merged));
    const execRes = await tx.exec();
    if (execRes !== null) {
      return { ok: true, merged };
    }
  }
  return { ok: false, reason: 'merge_contention_exhausted' };
}

/** 产出需求分解的来源阶段（与 FALLBACK_RULE 对齐；不包含「需求评审」以免摘抄纯评审结论而非拆解） */
export const DECOMPOSITION_SOURCE_STAGES = ['需求分析', '设计拆解', '方案评审'];

/**
 * OR 三联审管线：fallback 规则的 id 固定为 `or_triage`；Stream 匹配到磁盘上的衍生规则时使用 `or_derived_*`，
 * 阶段模板与 FALLBACK 一致但 workflowId 不同——特性生成与 dispatcher 注入必须同时认这两种。
 * @param {unknown} workflowId
 * @returns {boolean}
 */
export function isOrTriageFeatureSourceWorkflow(workflowId) {
  const w = String(workflowId || '').trim();
  return w === 'or_triage' || w.startsWith('or_derived_');
}

const FALLBACK_STAGE_TEMPLATE = [
  { name: '需求评审', agent: 'claude-agent', action: 'review_or' },
  { name: '需求分析', agent: 'cursor-agent', action: 'clarify_or' },
  { name: '设计拆解', agent: 'chenzhengchang', action: 'design_breakdown' },
  { name: '方案评审', agent: 'claude-agent', action: 'review_design' },
];

const DEFAULT_ESCALATION = { max_retries: 3, timeout_seconds: 300, alert_to: 'feishu' };

/** @typedef {{ name: string, inputs: string, outputs: string, acceptance: string }} FeatureUnitSpec */

/** 与 status.sanitizeSegment 对齐 */
function sanitizeSegment(s, maxLen) {
  let x = String(s || '').trim();
  x = x.replace(/[\r\n\0]/g, '');
  x = x.replace(/[^a-zA-Z0-9_.:-]/g, '_');
  return x.slice(0, maxLen || 160);
}

function sanitizeRuleId(part) {
  const b = sanitizeSegment(part, 48).replace(/_+/g, '_').replace(/^_|_$/g, '');
  return b || 'rule';
}

function escapeRegex(str) {
  return String(str).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/** 触发 pattern：取向量关键词，避免过长与空匹配 */
function buildTriggerPattern(text) {
  const t = String(text || '').replace(/\s+/g, '');
  const chunk = t.slice(0, 48);
  if (chunk.length >= 4) return escapeRegex(chunk);
  return 'OR';
}

function runStatusKey(runId) {
  const id = sanitizeSegment(runId, 120);
  return `workflow:run:${id}:status`;
}

/**
 * @param {unknown[]} stageOutputs
 * @param {string[]} allowedStages 阶段名白名单（顺序按 stageOutputs 出现顺序抽取）
 */
export function mergeStageSummaries(stageOutputs, allowedStages = DECOMPOSITION_SOURCE_STAGES) {
  const allow = new Set(allowedStages);
  const outs = Array.isArray(stageOutputs) ? stageOutputs : [];
  const parts = [];
  for (const o of outs) {
    if (!o || typeof o !== 'object') continue;
    const st = String(/** @type {{ stage?: unknown }} */ (o).stage ?? '').trim();
    const sm = String(/** @type {{ summary?: unknown }} */ (o).summary ?? '').trim();
    if (!allow.has(st) || !sm) continue;
    parts.push(`[${st}] ${sm}`);
  }
  return parts.join('\n\n');
}

/**
 * 从 stageOutputsJson + triggerText 拼出待分析全文（兼容旧测试/调试）
 * @deprecated 特性生成请以 mergeStageSummaries 为准
 */
export function mergeOrTriageSources(triggerText, ctx) {
  const parts = [];
  const t = String(triggerText || '').trim();
  if (t) parts.push(t);
  const outs = ctx && Array.isArray(ctx.stageOutputs) ? ctx.stageOutputs : [];
  for (const o of outs) {
    if (!o || typeof o !== 'object') continue;
    const st = String(o.stage || '').trim();
    const sm = String(o.summary || '').trim();
    if (sm) parts.push(`[${st}] ${sm}`);
  }
  return parts.join('\n\n');
}

/**
 * 取「需求正文」第一节首行作为标题；否则取全文首行非空
 * @param {string} fullText
 * @returns {string}
 */
export function pickPrimaryTitle(fullText) {
  const text = String(fullText || '');
  const bodyMatch = text.match(/##\s*需求正文\s*([\s\S]*?)(?=##\s|$)/);
  const section = bodyMatch ? bodyMatch[1] : text;
  const lines = section.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  for (const line of lines) {
    if (line.startsWith('#')) continue;
    const cleaned = line.replace(/^[-*•\d.)\s]+/, '').trim();
    if (cleaned.length >= 2) return cleaned.slice(0, 200);
  }
  return 'OR 衍生特性';
}

/**
 * 解析「子特性 / 拆分」类列表（在需求分解相关章节下抓取 bullet）
 * @param {string} fullText
 * @returns {string[]}
 */
export function extractBulletFeatureNames(fullText) {
  const text = String(fullText || '');
  /** 含「特性」「拆解」「模块」「功能」「分解」「单元」等的标题 */
  const secRe = /##+\s*[^\n]*(?:特性|拆解|模块|功能|子项|分解|拆分|单元|FU|工作流)[^\n]*/gi;
  const names = new Set();
  let m;
  while ((m = secRe.exec(text)) !== null) {
    const start = m.index + m[0].length;
    const rest = text.slice(start, start + 8000);
    const lines = rest.split(/\r?\n/);
    for (const line of lines) {
      const tr = line.trim();
      if (/^##+\s/.test(tr)) break;
      const um = tr.match(/^[-*•]\s+(.+)/);
      if (um) {
        const name = um[1].replace(/`+/g, '').replace(/^\*\*|\*\*$/g, '').trim();
        if (name.length >= 2 && name.length <= 240) names.add(name.slice(0, 240));
      }
      const nm = tr.match(/^[-*•]\s*\*\*(.+?)\*\*[：:]/);
      if (nm) {
        const name = nm[1].replace(/`+/g, '').trim();
        if (name.length >= 2 && name.length <= 240) names.add(name.slice(0, 240));
      }
    }
  }
  return [...names];
}

/** @param {Record<string, unknown>} obj */
export function normalizeJsonFeaturePayload(obj) {
  if (!obj || typeof obj !== 'object') return null;

  /** @type {(k: string[]) => string} */
  function get(keys) {
    for (const k of keys) {
      if (!(k in obj)) continue;
      const v = obj[k];
      if (v == null) continue;
      const s = String(v).trim();
      if (s) return s;
    }
    return '';
  }

  const name = get([
    'name', 'title', '名称', 'featureName', 'feature', 'unit', 'functionalUnit',
  ]);
  if (!name) return null;

  return {
    name: name.slice(0, 240),
    inputs: get([
      'inputs', 'input', 'inputsDescription', '输入', '输入说明',
    ]).slice(0, 12000),
    outputs: get([
      'outputs', 'output', '产出', '输出', '输出说明',
    ]).slice(0, 12000),
    acceptance: get([
      'acceptance', 'acceptanceCriteria', 'criteria', '验收', '验收标准', 'ac',
    ]).slice(0, 12000),
  };
}

/**
 * 去掉文本中**最后一个** ```json … ``` 代码块（与 extractJsonFenceFeatureUnits 的 fence 规则一致），
 * 供 shrink 时对叙事部分单独截断而不破坏已解析出的 functionalUnits 结构字段。
 * @param {string} text
 */
export function stripLastJsonFenceBlock(text) {
  const s = String(text || '');
  const fenceRe = /```(?:json|JSON|yaml|YAML)?\s*[\s\S]*?```/g;
  let m;
  let lastStart = -1;
  let lastLen = 0;
  while ((m = fenceRe.exec(s)) !== null) {
    lastStart = m.index;
    lastLen = m[0].length;
  }
  if (lastStart < 0) return s;
  return (s.slice(0, lastStart) + s.slice(lastStart + lastLen)).replace(/\s+$/u, '');
}

/**
 * 从 fenced JSON 解析功能单元。若存在多段 fence，取**最后一次**成功解析结果
 * （OR 要求程序块在文末，避免正文里较早的示例 JSON 抢答）。
 * @param {string} raw
 */
export function extractJsonFenceFeatureUnits(raw) {
  const text = String(raw || '');
  const fenceRe = /```(?:json|JSON|yaml|YAML)?\s*([\s\S]*?)```/g;
  let m;
  /** @type {FeatureUnitSpec[]} */
  let lastGood = [];
  while ((m = fenceRe.exec(text)) !== null) {
    const inner = m[1].trim();
    if (!inner.startsWith('{') && !inner.startsWith('[')) continue;

    try {
      const data = JSON.parse(inner);
      if (Array.isArray(data)) {
        const units = [];
        for (const item of data) {
          const x = normalizeJsonFeaturePayload(item);
          if (x) units.push(x);
        }
        if (units.length) lastGood = units;
      } else if (data && typeof data === 'object') {
        const d = /** @type {Record<string, unknown>} */ (data);
        const arrRaw = d.functionalUnits ?? d.units ?? d.features ?? d.decomposition;
        if (!Array.isArray(arrRaw)) continue;
        const units = [];
        for (const item of arrRaw) {
          const x = normalizeJsonFeaturePayload(item);
          if (x) units.push(x);
        }
        if (units.length) lastGood = units;
      }
    } catch {
      continue;
    }
  }
  return lastGood;
}

/**
 * 无 fence 时尝试把整段文本当作 JSON（例如测试或代理直接输出对象）。
 * @param {string} text
 * @returns {FeatureUnitSpec[]}
 */
function tryParseWholeObjectFunctionalUnits(text) {
  const t = String(text || '').trim();
  if (!t.startsWith('{')) return [];
  try {
    const data = JSON.parse(t);
    if (!data || typeof data !== 'object' || Array.isArray(data)) return [];
    const d = /** @type {Record<string, unknown>} */ (data);
    const arrRaw = d.functionalUnits ?? d.units ?? d.features ?? d.decomposition;
    if (!Array.isArray(arrRaw)) return [];
    const units = [];
    for (const item of arrRaw) {
      const x = normalizeJsonFeaturePayload(item);
      if (x) units.push(x);
    }
    return units;
  } catch {
    return [];
  }
}

/** JSON 对象或 fenced JSON；不含 bullet 备选（由 extractFeatureUnits 负责）。 */
function extractStructuredUnitsFromSummaryText(text) {
  let u = tryParseWholeObjectFunctionalUnits(text);
  if (!u.length) u = extractJsonFenceFeatureUnits(text);
  return u;
}

/** @param {string} decompositionText mergeStageSummaries 输出 */
export function extractFeatureUnits(decompositionText) {
  let units = tryParseWholeObjectFunctionalUnits(decompositionText);
  if (!units.length) units = extractJsonFenceFeatureUnits(decompositionText);
  if (!units.length) {
    const bullets = extractBulletFeatureNames(decompositionText);
    if (bullets.length) units = bullets.map((b) => ({ name: b, inputs: '', outputs: '', acceptance: '' }));
  }
  return units;
}

/** 同一批次内同名功能单元：后写入覆盖先写入（通常为更晚的阶段结论） */
function dedupeFeatureUnitsByName(units) {
  const map = new Map();
  for (const u of units) {
    const k = String(u.name || '').trim().toLowerCase();
    if (!k) continue;
    map.set(k, u);
  }
  return [...map.values()];
}

/**
 * 将 stageOutputs 上的 functionalUnits 规范为数组（兼容 JSON 字符串、或包一层 `{ functionalUnits }` 的字符串）。
 * @param {unknown} raw
 * @returns {unknown[]|null}
 */
export function coerceFunctionalUnitsArray(raw) {
  if (raw == null) return null;
  if (Array.isArray(raw)) return raw;
  if (typeof raw === 'string') {
    const t = raw.trim();
    if (!t) return null;
    try {
      const p = JSON.parse(t);
      if (Array.isArray(p)) return p;
      if (p && typeof p === 'object' && Array.isArray(/** @type {Record<string, unknown>} */ (p).functionalUnits))
        return /** @type {Record<string, unknown[]>} */ (p).functionalUnits;
    } catch {
      return null;
    }
  }
  return null;
}

/**
 * 从各阶段 stageOutputs 条目收集拆解结果：
 * - 优先使用各阶段记录在 `functionalUnits` 的结构化数组（机器路径，不落回 bullet 抄袭）
 * - 否则再在合并文本上走 JSON fenced → bullets 备选
 *
 * @param {unknown[]} stageOutputs
 * @param {string[]} allowedStages
 * @returns {FeatureUnitSpec[]}
 */
export function collectFeatureUnitsFromStageOutputs(stageOutputs, allowedStages = DECOMPOSITION_SOURCE_STAGES) {
  const allow = new Set(allowedStages);
  const outs = Array.isArray(stageOutputs) ? stageOutputs : [];
  const structured = [];
  for (const o of outs) {
    if (!o || typeof o !== 'object') continue;
    const st = String(/** @type {{ stage?: unknown }} */ (o).stage ?? '').trim();
    if (!allow.has(st)) continue;
    const fuRaw = /** @type {{ functionalUnits?: unknown; summary?: unknown }} */ (o).functionalUnits;
    let fu = coerceFunctionalUnitsArray(fuRaw);
    if (!fu) {
      const sm = String(/** @type {{ summary?: unknown }} */ (o).summary ?? '');
      const fromText = extractStructuredUnitsFromSummaryText(sm);
      if (fromText.length) fu = fromText;
    }
    if (!fu) continue;
    for (const item of fu) {
      if (typeof item === 'string') {
        const t = item.trim();
        if (!t) continue;
        try {
          const inner = JSON.parse(t);
          const norm = normalizeJsonFeaturePayload(inner);
          if (norm) structured.push(norm);
        } catch {
          /* skip */
        }
        continue;
      }
      const norm = normalizeJsonFeaturePayload(item);
      if (norm) structured.push(norm);
    }
  }
  const deduped = dedupeFeatureUnitsByName(structured);
  if (deduped.length) return deduped;
  return extractFeatureUnits(mergeStageSummaries(stageOutputs, allowedStages));
}

/**
 * @param {import('ioredis').default} redis
 * @param {Record<string, string>} runSnap status hash
 * @param {string} rulesDir
 */
export async function generateFeaturesForOrTriageRun(redis, runSnap, rulesDir) {
  if (!redis || !runSnap) return { ok: false, reason: 'bad args' };
  const workflowId = String(runSnap.workflowId || '').trim();
  if (!isOrTriageFeatureSourceWorkflow(workflowId)) {
    return { ok: true, skipped: true, reason: 'not_or_triage_pipeline' };
  }

  const runId = String(runSnap.runId || '').trim();
  if (!runId) return { ok: false, reason: 'no runId' };

  const traceIdForLog = String(runSnap.traceId || '').trim();
  const orAnchorForLog = String(runSnap.orAnchor || '').trim();

  const key = runStatusKey(runId);
  const already = String(runSnap.derivedFeatureIds || '').trim();
  if (already) {
    try {
      const parsed = JSON.parse(already);
      if (Array.isArray(parsed) && parsed.length) return { ok: true, skipped: true, reason: 'already derived' };
    } catch { /* continue */ }
  }

  let ctx = {};
  emitWorkflowTraceV1({
    op: 'redis_stage_outputs_hydrate',
    runId,
    orAnchor: orAnchorForLog,
    traceId: traceIdForLog,
    stage: 'generateFeaturesForOrTriageRun',
    phase: 'before_parse',
    ok: true,
    reasonSummary: 'calling hydrateStageOutputsJson',
  });
  const hydrated = hydrateStageOutputsJson(runSnap.stageOutputsJson, {
    treatMissingAsEmpty: true,
    treatSyntaxErrorAsEmpty: true,
  });
  if (hydrated.ok) {
    ctx = hydrated.priorSnapshot;
  }

  /** @type {unknown[]} */
  const stageOutputs = Array.isArray(ctx.stageOutputs)
    ? /** @type {unknown[]} */ (ctx.stageOutputs)
    : [];
  emitWorkflowTraceV1({
    op: 'redis_stage_outputs_hydrate',
    runId,
    orAnchor: orAnchorForLog,
    traceId: traceIdForLog,
    stage: 'generateFeaturesForOrTriageRun',
    phase: 'after_parse',
    ok: hydrated.ok,
    reasonSummary: hydrated.ok
      ? `hitField=${hydrated.meta.hitField}; stageOutputsLen=${stageOutputs.length}; parseMs=${hydrated.meta.parseMs}`
      : `hydrate_failed code=${hydrated.code}`,
    hitField: hydrated.ok ? hydrated.meta.hitField : undefined,
    hydrateCode: hydrated.ok ? undefined : hydrated.code,
    stageOutputsLen: stageOutputs.length,
    parseMs: hydrated.ok ? hydrated.meta.parseMs : hydrated.meta?.parseMs,
  });
  /** @type {FeatureUnitSpec[]} */
  let units = collectFeatureUnitsFromStageOutputs(stageOutputs);

  if (!units.length) {
    console.warn('[feature-generator] skipped: no decomposition in stageOutputs', runId);
    return { ok: true, skipped: true, reason: 'no_decomposition_in_stage_outputs' };
  }

  const bumpRet = await bumpFeatureCounterIfBehind(redis);
  if (!bumpRet.ok && bumpRet.reason) {
    console.warn('[feature-generator] bumpFeatureCounterIfBehind:', bumpRet.reason);
  }

  const orAnchor = String(runSnap.orAnchor || '').trim();

  const derived = [];
  const ruleFiles = [];
  /** 本 run 新增的特性行，稍后用 mergeAppendFeaturesList 原子追加到 Redis */
  const newFeatureRows = [];

  await fs.mkdir(rulesDir, { recursive: true });

  for (let i = 0; i < units.length; i++) {
    /** @type {FeatureUnitSpec} */
    const u = units[i];
    const name = u.name.trim();
    if (!name) continue;

    const n = await redis.incr(FEATURE_COUNTER_KEY);
    const featureId = `feat-${n}`;

    const ruleSlug = sanitizeRuleId(`${orAnchor || 'or'}_${i}_${name}`).slice(0, 40);
    const ruleId = `or_derived_${ruleSlug}_${runId.slice(0, 8)}`;

    /** @typedef {typeof FALLBACK_STAGE_TEMPLATE[number] & Record<string,string>} StageRow */
    // `stages` 即本特性的串联工作流定义，可按单个功能单元再继续分化
    const rule = {
      id: ruleId,
      name,
      linkedFeatureId: featureId,
      derivedFromRun: runId,
      orAnchor: orAnchor || '',
      workflowTemplate: 'or_triage',
      functionalUnitSpec: {
        inputs: u.inputs || '',
        outputs: u.outputs || '',
        acceptanceCriteria: u.acceptance || '',
      },
      trigger: {
        source: 'human_chat',
        pattern: buildTriggerPattern(name),
      },
      stages: FALLBACK_STAGE_TEMPLATE.map((s) => ({ ...s })),
      escalation: { ...DEFAULT_ESCALATION },
    };

    const fname = `${sanitizeRuleId(ruleId)}.json`;
    const fpath = path.join(rulesDir, fname);
    await fs.writeFile(fpath, `${JSON.stringify(rule, null, 2)}\n`, 'utf8');
    ruleFiles.push(fpath);

    newFeatureRows.push({
      id: featureId,
      name,
      owner: '',
      // OR 衍生条目：需求分解已落库，区别于人工「规划中」占位（P0-003 /api/features 看板）
      status: '已生成',
      phase: '设计',
      archived: false,
      sourceRunId: runId,
      orAnchor: orAnchor || '',
      derivedRuleId: ruleId,
      derivedRuleBasename: fname,
      workflowTemplate: 'or_triage',
      inputs: u.inputs || '',
      outputs: u.outputs || '',
      acceptanceCriteria: u.acceptance || '',
    });

    derived.push({ featureId, ruleId });
  }

  const mergeResult = await mergeAppendFeaturesList(redis, FEATURES_KEY, newFeatureRows);
  if (!mergeResult.ok) {
    console.error('[feature-generator] failed to merge workflow:features', runId, mergeResult.reason);
    return { ok: false, reason: mergeResult.reason, derived, ruleFiles };
  }

  const primaryFeatureId = derived[0]?.featureId || '';
  await redis.hset(key, {
    derivedFeatureIds: JSON.stringify(derived.map((d) => d.featureId)),
    derivedRules: JSON.stringify(derived),
    featureId: primaryFeatureId,
  });

  return { ok: true, derived, ruleFiles };
}
