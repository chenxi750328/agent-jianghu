/**
 * Execute a workflow stage by spawning an OpenClaw sub-agent session.
 */
import fetch from 'node-fetch';

/** 完整 POST 地址（与 bridge.js `/spawn` 对齐）；可用 OPENCLAW_API_URL 覆盖。 */
const DEFAULT_SPAWN_URL = 'http://127.0.0.1:19802/spawn';

export async function dispatchStage(
  {
    workflowId,
    stageName,
    agentId,
    action,
    context = {},
    timeoutSeconds = 120,
  },
  fetchImpl = fetch
) {
  const url = (process.env.OPENCLAW_API_URL || DEFAULT_SPAWN_URL).replace(/\/$/, '');

  const taskLines = [
    `[workflow:${workflowId}] stage="${stageName}" action="${action}"`,
    `context: ${JSON.stringify(context)}`,
  ];
  const task = taskLines.join('\n');

  // taskName must match [a-z][a-z0-9_]* (max 64 chars)
  const safeName = `wf_${workflowId}_${stageName}`.replace(/[^a-z0-9_]/gi,'_').toLowerCase().slice(0,64);
  const body = {
    agentId,
    task,
    taskName: safeName,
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
      throw new Error(`OpenClaw spawn failed HTTP ${res.status}: ${text.slice(0, 800)}`);
    }
    if (!json || json.status !== 'accepted') {
      throw new Error(`OpenClaw spawn not accepted: ${text.slice(0, 800)}`);
    }

    return { ok: true, status: res.status, json, raw: text };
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
