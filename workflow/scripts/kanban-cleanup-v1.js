#!/usr/bin/env node
/**
 * 看板清场 v1 — CLEAN-001 / VP 复验用
 * 用法: node scripts/kanban-cleanup-v1.js [--dry-run]
 */
const BASE = process.env.WORKFLOW_HTTP || 'http://127.0.0.1:19801';

const DELETE_ANCHOR_RE =
  /baseline|vitest|pm-verify|E2BIG|chenzhengqi|OR-[1-5](-|$)|rebuild|1779586694176/i;

/** @param {string} path @param {RequestInit} [init] */
async function api(path, init) {
  const r = await fetch(`${BASE}${path}`, init);
  const t = await r.text();
  let j;
  try {
    j = JSON.parse(t);
  } catch {
    j = t;
  }
  if (!r.ok) throw new Error(`${path} ${r.status}: ${typeof j === 'object' ? JSON.stringify(j) : j}`);
  return j;
}

async function main() {
  const dry = process.argv.includes('--dry-run');
  console.log('kanban-cleanup-v1', dry ? 'DRY-RUN' : 'LIVE', BASE);

  const ors = await api('/api/ors');
  let del = 0;
  for (const o of ors) {
    const anchor = String(o.orAnchor || '');
    const runId = String(o.runId || '');
    if (!runId) continue;
  const junk =
      DELETE_ANCHOR_RE.test(anchor) ||
      DELETE_ANCHOR_RE.test(String(o.triggerText || '')) ||
      (o.state === 'failed' && /^OR-[1-5]/i.test(anchor));
    if (!junk) {
      console.log('  keep OR', anchor.slice(0, 40), runId.slice(0, 8));
      continue;
    }
    console.log('  delete OR', anchor.slice(0, 40), runId.slice(0, 8), o.state);
    if (!dry) {
      await api(`/api/ors/${encodeURIComponent(runId)}`, { method: 'DELETE' });
      del++;
    }
  }

  const features = await api('/api/features');
  if (!Array.isArray(features)) throw new Error('features not array');
  const now = new Date().toISOString();
  let arch = 0;
  for (const f of features) {
    if (f.archived) continue;
    /** OR 流水线衍生条目：曾误被当成「无主规划中」占位卡批量归档 — 必须由人工或门禁显式收口 */
    if (String(f.sourceRunId || '').trim() || String(f.derivedRuleId || '').trim()) {
      console.log('  keep feat lineage', f.id, (f.name || '').slice(0, 40));
      continue;
    }
    const status = String(f.status || '');
    const phase = String(f.phase || '');
    const owner = String(f.owner || '').trim();
    const keep =
      status === '已完成' ||
      status === '开发中' ||
      status === '测试中' ||
      status === '已交付' ||
      (status === '规划中' && owner);
    if (keep) {
      console.log('  keep feat', f.id, status, (f.name || '').slice(0, 40));
      continue;
    }
    f.archived = true;
    f.archivedAt = now;
    f.archivedReason = 'bulk-planning-cleanup-v1';
    arch++;
    console.log('  archive feat', f.id, (f.name || '').slice(0, 50));
  }
  if (!dry && arch) {
    await api('/api/features', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(features),
    });
  }

  console.log(`DONE deletes=${del} archives=${arch} (dry=${dry})`);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
