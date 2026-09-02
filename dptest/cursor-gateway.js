#!/usr/bin/env node
/**
 * cursor-gateway.js v2 — OpenAI-compatible gateway wrapping the local Cursor CLI
 * (cursor-agent) so DeepSeek Harness (dsh-llm-pi-ai) can list and select
 * Cursor models like any other provider.
 *
 * v2 additions (hot-start / session / context management):
 *  - Persistent DSH-session -> cursor chatId mapping (~/.dsh/cursor-gateway-state.json).
 *  - Session key = sha1(system text + first user text + model): stable across the
 *    rounds of one DSH session, distinct across sessions/models.
 *  - Warm rounds resume the cursor chat via `--resume <chatId>` and send only the
 *    last user message (delta), skipping the full-history prefill.
 *  - Per-session-key serialization so cursor resume semantics are not interleaved.
 *  - LRU cap + expiry on the mapping; resume failure falls back to a fresh chat.
 *
 *   GET  /v1/models           -> model catalog
 *   POST /v1/chat/completions -> non-stream or SSE stream
 *   GET  /healthz             -> liveness
 *   GET  /state               -> session map snapshot (ops)
 *
 * No dependencies: node built-ins only.
 */
'use strict';

const http = require('http');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const os = require('os');

const PORT = Number(process.env.CURSOR_GATEWAY_PORT || 45200);
const HOST = process.env.CURSOR_GATEWAY_HOST || '127.0.0.1';
const AGENT_SH = process.env.CURSOR_AGENT_SH || path.join(__dirname, 'cursor-agent.sh');
const WORKSPACE = process.env.CURSOR_GATEWAY_WORKSPACE || __dirname;
const STATE_FILE = process.env.CURSOR_GATEWAY_STATE_FILE || path.join(os.homedir(), '.dsh', 'cursor-gateway-state.json');
const SESSION_TTL_MS = Number(process.env.CURSOR_GATEWAY_SESSION_TTL_MS || 7 * 24 * 3600 * 1000);
const SESSION_MAX = Number(process.env.CURSOR_GATEWAY_SESSION_MAX || 100);
const DEBUG = !!process.env.CURSOR_GATEWAY_DEBUG;

function log(...a) { if (DEBUG) console.log('[cursor-gateway]', ...a); }

// ---------------------------------------------------------------------------
// Model catalog. `id` is what DSH lists; `cursorModel` is what cursor-agent
// receives via --model.
// ---------------------------------------------------------------------------
const MODELS = [
  { id: 'cursor-auto',               name: 'Cursor Auto',                cursorModel: 'auto',                  contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-xhigh',     name: 'Cursor Grok 4.6 XHigh',      cursorModel: 'cursor-grok-4.6-xhigh', contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-high',      name: 'Cursor Grok 4.6 High',       cursorModel: 'cursor-grok-4.6-high',  contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-medium',    name: 'Cursor Grok 4.6 Medium',     cursorModel: 'cursor-grok-4.6-medium', contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-low',       name: 'Cursor Grok 4.6 Low',        cursorModel: 'cursor-grok-4.6-low',   contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.5-high',      name: 'Cursor Grok 4.5 High',       cursorModel: 'cursor-grok-4.5-high',  contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-composer-2.5',       name: 'Cursor Composer 2.5',        cursorModel: 'composer-2.5',          contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-kimi-k3-high',       name: 'Cursor Kimi K3 High',        cursorModel: 'kimi-k3-high',          contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-glm-5.2-high',       name: 'Cursor GLM 5.2 High',        cursorModel: 'glm-5.2-high',          contextWindow: 200000, maxTokens: 16384 },
];

function resolveCursorModel(id) {
  const m = MODELS.find((x) => x.id === id);
  return m ? m.cursorModel : (id || 'auto');
}

// ---------------------------------------------------------------------------
// Session map (persisted). key: hash(system+firstUser+model) -> { chatId, lastSeen }
// ---------------------------------------------------------------------------
let sessionMap = new Map();
try {
  const raw = JSON.parse(fs.readFileSync(STATE_FILE, 'utf8'));
  sessionMap = new Map(Object.entries(raw.sessions || {}));
  log(`loaded ${sessionMap.size} sessions from ${STATE_FILE}`);
} catch { log('no state file yet'); }

function persistState() {
  try {
    fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true });
    fs.writeFileSync(STATE_FILE, JSON.stringify({ sessions: Object.fromEntries(sessionMap) }, null, 2));
  } catch (e) { log('persist failed:', e.message); }
}

function pruneState() {
  const now = Date.now();
  for (const [k, v] of sessionMap) {
    if (now - (v.lastSeen || 0) > SESSION_TTL_MS) sessionMap.delete(k);
  }
  if (sessionMap.size > SESSION_MAX) {
    const sorted = [...sessionMap.entries()].sort((a, b) => (a[1].lastSeen || 0) - (b[1].lastSeen || 0));
    while (sessionMap.size > SESSION_MAX) sessionMap.delete(sorted.shift()[0]);
  }
}

function sessionKeyFor(messages, model) {
  const system = (messages.find((m) => m.role === 'system') || {}).content || '';
  const firstUser = (messages.find((m) => m.role === 'user') || {}).content || '';
  const sys = typeof system === 'string' ? system : JSON.stringify(system);
  const fu = typeof firstUser === 'string' ? firstUser : JSON.stringify(firstUser);
  return crypto.createHash('sha1').update(`${model}\u0000${sys}\u0000${fu}`).digest('hex').slice(0, 20);
}

function lastUserText(messages) {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.role !== 'user') continue;
    if (typeof m.content === 'string') return m.content;
    if (Array.isArray(m.content)) {
      const t = m.content.filter((c) => c && c.type === 'text').map((c) => c.text).join('\n');
      if (t) return t;
    }
  }
  return '';
}

// ---------------------------------------------------------------------------
// Prompt rendering (fresh chat only)
// ---------------------------------------------------------------------------
function renderPrompt(messages) {
  const parts = [];
  for (const msg of messages || []) {
    const role = msg.role || 'user';
    let content = '';
    if (typeof msg.content === 'string') content = msg.content;
    else if (Array.isArray(msg.content)) {
      content = msg.content.filter((c) => c && typeof c === 'object' && c.type === 'text').map((c) => c.text).join('\n');
    }
    if (!content) continue;
    parts.push(`<${role}>\n${content}\n</${role}>`);
  }
  return parts.join('\n\n');
}

// ---------------------------------------------------------------------------
// cursor-agent child process
// ---------------------------------------------------------------------------
function spawnAgent(cursorModel, prompt, resumeChatId) {
  const args = [
    '-p',
    '--output-format', 'stream-json',
    '--stream-partial-output',
    '--model', cursorModel,
    '--trust',
    '--workspace', WORKSPACE,
  ];
  if (resumeChatId) args.push('--resume', resumeChatId);
  args.push(prompt);
  log(`spawn: --model ${cursorModel}${resumeChatId ? ` --resume ${resumeChatId}` : ''} prompt=${String(prompt).slice(0, 60)}...`);
  return spawn(AGENT_SH, args, { cwd: WORKSPACE, env: { ...process.env }, stdio: ['ignore', 'pipe', 'pipe'] });
}

// ---------------------------------------------------------------------------
// SSE helpers
// ---------------------------------------------------------------------------
function sse(res, obj) { res.write(`data: ${JSON.stringify(obj)}\n\n`); }

// ---------------------------------------------------------------------------
// POST /v1/chat/completions
// ---------------------------------------------------------------------------
function handleChat(req, res) {
  let raw = '';
  req.on('data', (c) => { raw += c; });
  req.on('end', () => {
    let payload;
    try { payload = JSON.parse(raw || '{}'); } catch {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: { message: 'invalid JSON body', type: 'invalid_request_error' } }));
      return;
    }

    const stream = !!payload.stream;
    const cursorModel = resolveCursorModel(payload.model);
    const messages = Array.isArray(payload.messages) ? payload.messages : [];
    const key = sessionKeyFor(messages, cursorModel);
    const delta = lastUserText(messages); // warm-round prompt
    const freshPrompt = renderPrompt(messages); // cold-round prompt

    const run = async () => {
      const entry = sessionMap.get(key);
      const resumeId = entry && entry.chatId ? entry.chatId : null;
      // Warm: send only the delta. Cold: full render, then capture chatId.
      const prompt = resumeId ? delta : freshPrompt;
      if (!prompt) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: { message: 'no user content to send' } }));
        return;
      }

      const child = spawnAgent(cursorModel, prompt, resumeId);
      let stderrBuf = '';
      let stdoutBuf = '';
      const acc = { content: '', reasoning: '' };
      let capturedChatId = resumeId;
      let result = null;
      let attempt = 0; // resume failure fallback
      const started = Date.now();

      if (stream) {
        res.writeHead(200, {
          'Content-Type': 'text/event-stream',
          'Cache-Control': 'no-cache',
          Connection: 'keep-alive',
          'Access-Control-Allow-Origin': '*',
        });
        sse(res, { id: `chatcmpl-${Date.now()}`, object: 'chat.completion.chunk', created: Math.floor(Date.now() / 1000), model: payload.model, choices: [{ index: 0, delta: { role: 'assistant' }, finish_reason: null }] });
      } else {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
      }

      function onLine(line) {
        const trimmed = line.trim();
        if (!trimmed) return;
        let evt;
        try { evt = JSON.parse(trimmed); } catch { return; }
        if (evt.type === 'system' && evt.subtype === 'init' && evt.session_id) {
          capturedChatId = evt.session_id;
        } else if (evt.type === 'assistant') {
          // Prefix-dedup: skip replays, emit deltas, else independent slice.
          const texts = (evt.message && evt.message.content || [])
            .filter((c) => c && c.type === 'text')
            .map((c) => c.text || '');
          for (const t of texts) {
            if (!t) continue;
            if (acc.content && (t === acc.content || acc.content.startsWith(t))) continue;
            let d = t;
            if (t.startsWith(acc.content) && acc.content.length < t.length) d = t.slice(acc.content.length);
            acc.content = (acc.content && t.startsWith(acc.content)) ? t : acc.content + t;
            if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { content: d }, finish_reason: null }] });
          }
        } else if (evt.type === 'thinking' && evt.subtype === 'delta' && typeof evt.text === 'string') {
          if (evt.text) {
            acc.reasoning += evt.text;
            if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { reasoning_content: evt.text }, finish_reason: null }] });
          }
        } else if (evt.type === 'result') {
          result = evt;
        }
      }

      child.stdout.on('data', (buf) => {
        stdoutBuf += buf.toString('utf8');
        let idx;
        while ((idx = stdoutBuf.indexOf('\n')) >= 0) {
          const line = stdoutBuf.slice(0, idx);
          stdoutBuf = stdoutBuf.slice(idx + 1);
          onLine(line);
        }
      });
      child.stderr.on('data', (buf) => { stderrBuf += buf.toString('utf8'); });

      const fail = (msg, status) => {
        if (!res.headersSent) res.writeHead(status || 502, { 'Content-Type': 'application/json' });
        if (stream) { sse(res, { error: { message: msg } }); res.end(); }
        else res.end(JSON.stringify({ error: { message: msg, type: 'upstream_error' } }));
      };

      child.on('error', (err) => fail(`spawn failed: ${err.message}`));

      child.on('close', (code) => {
        const ok = result && !result.is_error;
        const elapsed = Date.now() - started;
        if (!ok) {
          // Resume may fail if the server-side chat expired; retry once cold.
          if (resumeId && attempt === 0) {
            attempt = 1;
            log(`resume ${resumeId} failed (${code}); retrying fresh`);
            sessionMap.delete(key);
            persistState();
            // Re-run the whole request cold (recursion depth 1).
            child.kill();
            runColdFallback();
            return;
          }
          fail((result && result.result) || stderrBuf || `cursor-agent exited with code ${code}`, 502);
          return;
        }
        // Success: remember/refresh the mapping.
        if (capturedChatId) {
          sessionMap.set(key, { chatId: capturedChatId, lastSeen: Date.now() });
          pruneState();
          persistState();
          log(`session ${key} -> ${capturedChatId} (${elapsed}ms, warm=${!!resumeId})`);
        }
        const usage = result && result.usage
          ? { prompt_tokens: result.usage.inputTokens || 0, completion_tokens: result.usage.outputTokens || 0, total_tokens: (result.usage.inputTokens || 0) + (result.usage.outputTokens || 0) }
          : undefined;
        if (stream) {
          const authoritative = (result && result.result) || '';
          if (authoritative && !authoritative.includes(acc.content)) {
            sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { content: authoritative }, finish_reason: null }] });
          }
          sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: {}, finish_reason: 'stop' }], usage });
          res.write('data: [DONE]\n\n');
          res.end();
        } else {
          res.end(JSON.stringify({
            id: `chatcmpl-${Date.now()}`,
            object: 'chat.completion',
            created: Math.floor(Date.now() / 1000),
            model: payload.model,
            choices: [{ index: 0, message: { role: 'assistant', content: (result && result.result) || acc.content || '' }, finish_reason: 'stop' }],
            usage,
          }));
        }
      });

      // Cold fallback run: fresh chat with full prompt, capture chatId.
      function runColdFallback() {
        const child2 = spawnAgent(cursorModel, freshPrompt, null);
        let buf2 = '';
        let stderr2 = '';
        let result2 = null;
        let chatId2 = null;
        const acc2 = { content: '', reasoning: '' };
        child2.stdout.on('data', (b) => {
          buf2 += b.toString('utf8');
          let i;
          while ((i = buf2.indexOf('\n')) >= 0) {
            const line = buf2.slice(0, i); buf2 = buf2.slice(i + 1);
            try {
              const evt = JSON.parse(line.trim());
              if (evt.type === 'system' && evt.subtype === 'init' && evt.session_id) chatId2 = evt.session_id;
              else if (evt.type === 'assistant') {
                const texts = (evt.message && evt.message.content || []).filter((c) => c && c.type === 'text').map((c) => c.text || '');
                for (const t of texts) {
                  if (!t) continue;
                  if (acc2.content && (t === acc2.content || acc2.content.startsWith(t))) continue;
                  let d = t;
                  if (t.startsWith(acc2.content) && acc2.content.length < t.length) d = t.slice(acc2.content.length);
                  acc2.content = (acc2.content && t.startsWith(acc2.content)) ? t : acc2.content + t;
                  if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { content: d }, finish_reason: null }] });
                }
              } else if (evt.type === 'thinking' && evt.subtype === 'delta' && evt.text) {
                acc2.reasoning += evt.text;
                if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { reasoning_content: evt.text }, finish_reason: null }] });
              } else if (evt.type === 'result') result2 = evt;
            } catch { /* ignore */ }
          }
        });
        child2.stderr.on('data', (b) => { stderr2 += b.toString('utf8'); });
        child2.on('error', (e) => fail(`spawn failed: ${e.message}`));
        child2.on('close', (code2) => {
          if (!result2 || result2.is_error) {
            fail((result2 && result2.result) || stderr2 || `cursor-agent exited with code ${code2}`, 502);
            return;
          }
          if (chatId2) {
            sessionMap.set(key, { chatId: chatId2, lastSeen: Date.now() });
            pruneState(); persistState();
            log(`session ${key} -> ${chatId2} (cold fallback, ${Date.now() - started}ms)`);
          }
          const usage2 = result2.usage ? { prompt_tokens: result2.usage.inputTokens || 0, completion_tokens: result2.usage.outputTokens || 0, total_tokens: (result2.usage.inputTokens || 0) + (result2.usage.outputTokens || 0) } : undefined;
          if (stream) {
            const auth = (result2 && result2.result) || '';
            if (auth && !auth.includes(acc2.content)) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { content: auth }, finish_reason: null }] });
            sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: {}, finish_reason: 'stop' }], usage: usage2 });
            res.write('data: [DONE]\n\n'); res.end();
          } else {
            res.end(JSON.stringify({ id: `chatcmpl-${Date.now()}`, object: 'chat.completion', created: Math.floor(Date.now() / 1000), model: payload.model, choices: [{ index: 0, message: { role: 'assistant', content: (result2 && result2.result) || acc2.content || '' }, finish_reason: 'stop' }], usage: usage2 }));
          }
        });
      }
    };

    // Per-session serialization: cursor resume must not interleave.
    const prev = runQueues.get(key);
    const next = prev ? prev.then(run, run) : run();
    runQueues.set(key, next);
    next.finally(() => { if (runQueues.get(key) === next) runQueues.delete(key); });
  });
}

const runQueues = new Map();

// ---------------------------------------------------------------------------
// Router
// ---------------------------------------------------------------------------
const server = http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return; }

  const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  if (req.method === 'GET' && url.pathname === '/v1/models') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ object: 'list', data: MODELS.map((m) => ({ id: m.id, object: 'model', created: 0, owned_by: 'cursor-cli', contextWindow: m.contextWindow, maxTokens: m.maxTokens })) }));
    return;
  }
  if (req.method === 'POST' && url.pathname === '/v1/chat/completions') { handleChat(req, res); return; }
  if (req.method === 'GET' && url.pathname === '/state') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ count: sessionMap.size, sessions: Object.fromEntries(sessionMap) }, null, 2));
    return;
  }
  if (req.method === 'GET' && url.pathname === '/healthz') { res.writeHead(200, { 'Content-Type': 'text/plain' }); res.end('ok'); return; }
  res.writeHead(404, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ error: { message: `not found: ${req.method} ${url.pathname}` } }));
});

server.listen(PORT, HOST, () => {
  console.log(`[cursor-gateway] v2 listening on http://${HOST}:${PORT} (agent: ${AGENT_SH}, state: ${STATE_FILE})`);
});

process.on('SIGINT', () => process.exit(0));
process.on('SIGTERM', () => process.exit(0));
