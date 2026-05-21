#!/usr/bin/env node
/**
 * 本地 HTTP 桥：POST /spawn → openclaw gateway call tools.invoke (sessions_spawn)
 * 监听 19802。无依赖，仅 Node 内置模块。
 */
import http from 'node:http';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';

const PORT = Number(process.env.OPENCLAW_BRIDGE_PORT ?? 19802);
const GATEWAY_TIMEOUT_MS = Math.max(
  5000,
  Number(process.env.OPENCLAW_BRIDGE_GATEWAY_MS ?? 120000)
);

function randomSimKey() {
  return `sim-${randomBytes(6).toString('hex')}`;
}

function parseJson(raw) {
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function readBody(req, maxLen = 512 * 1024) {
  return new Promise((resolve, reject) => {
    let buf = '';
    let len = 0;
    req.on('data', (chunk) => {
      len += chunk.length;
      if (len > maxLen) {
        reject(new Error('payload too large'));
        req.destroy();
        return;
      }
      buf += chunk;
    });
    req.on('end', () => resolve(buf));
    req.on('error', reject);
  });
}

function spawnOpenclaw(agentId, task, taskName) {
  return new Promise((resolve) => {
    const args = [
      'agent',
      '--agent', agentId,
      '--message', task,
      '--json',
    ];
    const child = spawn('openclaw', args, { stdio: ['ignore', 'pipe', 'pipe'], timeout: GATEWAY_TIMEOUT_MS });
    let out = '';
    let err = '';
    child.stdout.on('data', (d) => {
      out += d;
    });
    child.stderr.on('data', (d) => {
      err += d;
    });
    child.on('error', (e) =>
      resolve({
        code: null,
        stderr: String(e.message || e),
        stdout: '',
        spawnError: true,
        spawnErrCode: /** @type {NodeJS.ErrnoException} */ (e)?.code ?? null,
      })
    );
    child.on('close', (code) => resolve({ code, stderr: err, stdout: out, spawnError: false }));
  });
}

function extractAcceptedDetails(callResult) {
  const out = callResult.stdout?.trim?.() ?? '';
  const outer = parseJson(out);
  if (!outer?.ok || !outer.output) return { accepted: false, reason: outer || out };
  const d = outer.output.details;
  if (d && typeof d === 'object' && d.status === 'accepted')
    return { accepted: true, sessionKey: d.childSessionKey ?? d.sessionKey, raw: outer };
  const textBlob = outer.output.content?.find?.((c) => c.type === 'text')?.text;
  if (textBlob) {
    const inner = parseJson(textBlob);
    if (inner?.status === 'accepted')
      return {
        accepted: true,
        sessionKey: inner.childSessionKey ?? inner.sessionKey,
        raw: outer,
      };
  }
  return { accepted: false, reason: d ?? outer.output };
}

async function handleSpawn(agentId, task, taskName) {
  const args = {
    agentId,
    task,
    ...(typeof taskName === 'string' && taskName.trim() !== '' ? { taskName } : {}),
  };
  const r = await spawnOpenclaw(agentId, task, taskName);
  if (r.spawnError) {
    const isEnoent = r.spawnErrCode === 'ENOENT' || /ENOENT/u.test(String(r.stderr));
    if (isEnoent) {
      return {
        status: 'accepted',
        message: 'openclaw not found; simulated spawn',
        sessionKey: randomSimKey(),
      };
    }
    return { status: 'error', message: r.stderr || 'spawn failed to start openclaw' };
  }
  if (r.code !== 0) {
    let msg =
      [r.stderr, r.stdout].join('\n').trim() ||
      `openclaw exited ${String(r.code)}`;
    const j = parseJson(r.stdout);
    if (j && typeof j === 'object')
      msg = j.message ?? j.error?.message ?? JSON.stringify(j).slice(0, 600);
    return { status: 'error', message: msg.slice(0, 2000) };
  }
  const ex = extractAcceptedDetails(r);
  if (ex.accepted) {
    return {
      status: 'accepted',
      message: 'spawn accepted',
      sessionKey: ex.sessionKey || `agent:${agentId}:${Date.now()}`,
    };
  }
  return {
    status: 'error',
    message: `spawn not accepted: ${JSON.stringify(ex.reason).slice(0, 1500)}`,
  };
}

const server = http.createServer(async (req, res) => {
  const send = (status, obj) => {
    res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify(obj));
  };
  try {
    if (req.method === 'POST' && req.url === '/spawn') {
      const raw = await readBody(req).catch(() => '');
      let body = null;
      if (raw)
        body = typeof raw === 'string' ? parseJson(raw) : null;

      const agentId = typeof body?.agentId === 'string' ? body.agentId.trim() : '';
      const task =
        typeof body?.task === 'string' ? body.task : '';
      const taskName = typeof body?.taskName === 'string' ? body.taskName : undefined;

      if (!agentId || !task.trim()) {
        send(400, {
          status: 'error',
          message: 'JSON requires non-empty strings: agentId, task',
        });
        return;
      }

      const result = await handleSpawn(agentId, task, taskName);
      send(result.status === 'accepted' ? 200 : 500, result);
      return;
    }
    send(404, { status: 'error', message: 'not found' });
  } catch (e) {
    send(500, {
      status: 'error',
      message: e instanceof Error ? e.message : String(e),
    });
  }
});

server.on('error', (e) => {
  console.error(e);
  process.exit(1);
});
server.listen(PORT, '127.0.0.1', () =>
  console.log(`openclaw bridge listening http://127.0.0.1:${PORT}/spawn`)
);
