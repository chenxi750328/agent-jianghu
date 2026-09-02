#!/usr/bin/env node
/**
 * cursor-gateway.js — OpenAI-compatible gateway wrapping the local Cursor CLI
 * (cursor-agent) so DeepSeek Harness (dsh-llm-pi-ai) can list and select
 * Cursor models like any other provider.
 *
 *   GET  /v1/models           -> model catalog
 *   POST /v1/chat/completions -> non-stream or SSE stream
 *   GET  /healthz             -> liveness
 *
 * Transport: each request spawns a fresh `cursor-agent -p --output-format
 * stream-json --stream-partial-output --model <m> "<prompt>"` child, parses
 * its JSON-lines stream, and re-emits text deltas as OpenAI SSE chunks.
 *
 * No dependencies: node built-ins only.
 */
'use strict';

const http = require('http');
const { spawn } = require('child_process');
const path = require('path');

const PORT = Number(process.env.CURSOR_GATEWAY_PORT || 45200);
const HOST = process.env.CURSOR_GATEWAY_HOST || '127.0.0.1';
const AGENT_SH = process.env.CURSOR_AGENT_SH || path.join(__dirname, 'cursor-agent.sh');
const WORKSPACE = process.env.CURSOR_GATEWAY_WORKSPACE || __dirname;

// ---------------------------------------------------------------------------
// Model catalog. `id` is what DSH lists; `cursorModel` is what cursor-agent
// receives via --model. Drawn from `cursor-agent models` output.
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
// Prompt rendering: OpenAI messages -> one flat prompt for the CLI.
// ---------------------------------------------------------------------------
function renderPrompt(messages) {
  const parts = [];
  for (const msg of messages || []) {
    const role = msg.role || 'user';
    let content = '';
    if (typeof msg.content === 'string') {
      content = msg.content;
    } else if (Array.isArray(msg.content)) {
      content = msg.content
        .filter((c) => c && typeof c === 'object' && c.type === 'text')
        .map((c) => c.text)
        .join('\n');
    }
    if (!content) continue;
    parts.push(`<${role}>\n${content}\n</${role}>`);
  }
  return parts.join('\n\n');
}

// ---------------------------------------------------------------------------
// cursor-agent child process
// ---------------------------------------------------------------------------
function spawnAgent(cursorModel, prompt) {
  const args = [
    '-p',
    '--output-format', 'stream-json',
    '--stream-partial-output',
    '--model', cursorModel,
    '--trust',
    '--workspace', WORKSPACE,
    prompt,
  ];
  const child = spawn(AGENT_SH, args, {
    cwd: WORKSPACE,
    env: { ...process.env },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  return child;
}

// ---------------------------------------------------------------------------
// SSE helpers
// ---------------------------------------------------------------------------
function sse(res, obj) {
  res.write(`data: ${JSON.stringify(obj)}\n\n`);
}

// ---------------------------------------------------------------------------
// POST /v1/chat/completions
// ---------------------------------------------------------------------------
function handleChat(req, res) {
  let raw = '';
  req.on('data', (c) => { raw += c; });
  req.on('end', () => {
    let payload;
    try {
      payload = JSON.parse(raw || '{}');
    } catch (e) {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: { message: 'invalid JSON body', type: 'invalid_request_error' } }));
      return;
    }

    const stream = !!payload.stream;
    const cursorModel = resolveCursorModel(payload.model);
    const prompt = renderPrompt(payload.messages);

    const child = spawnAgent(cursorModel, prompt);
    let stderrBuf = '';
    let stdoutBuf = '';
    const acc = { content: '', reasoning: '' };

    if (stream) {
      res.writeHead(200, {
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache',
        Connection: 'keep-alive',
        'Access-Control-Allow-Origin': '*',
      });
      sse(res, { id: `chatcmpl-${Date.now()}`, object: 'chat.completion.chunk', created: Math.floor(Date.now() / 1000), model: payload.model, choices: [{ index: 0, delta: { role: 'assistant' }, finish_reason: null }] });
    } else {
      res.writeHead(200, {
        'Content-Type': 'application/json',
        'Access-Control-Allow-Origin': '*',
      });
    }

    const lines = [];
    let result = null;

    function onLine(line) {
      const trimmed = line.trim();
      if (!trimmed) return;
      let evt;
      try { evt = JSON.parse(trimmed); } catch { return; }
      lines.push(evt);
      if (evt.type === 'assistant') {
        // cursor-agent emits three shapes: independent slices ("P","ONG","-"),
        // cumulative slices ("P","PONG","PONG-"), and a final full-text replay.
        // Forward each text exactly once with prefix-dedup: skip replays that
        // are a prefix of / equal to what we already sent; emit only the delta
        // beyond our accumulated text when a slice extends it; otherwise treat
        // the slice as new independent text.
        const texts = (evt.message && evt.message.content || [])
          .filter((c) => c && c.type === 'text')
          .map((c) => c.text || '');
        for (const t of texts) {
          if (!t) continue;
          if (acc.content && (t === acc.content || acc.content.startsWith(t))) {
            continue; // replay of already-sent text (prefix or equal)
          }
          let delta = t;
          if (t.startsWith(acc.content) && acc.content.length < t.length) {
            delta = t.slice(acc.content.length);
          }
          acc.content = (acc.content && t.startsWith(acc.content)) ? t : acc.content + t;
          if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { content: delta }, finish_reason: null }] });
        }
      } else if (evt.type === 'thinking' && evt.subtype === 'delta' && typeof evt.text === 'string') {
        const delta = evt.text;
        if (delta) {
          acc.reasoning += delta;
          if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { reasoning_content: delta }, finish_reason: null }] });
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

    child.on('error', (err) => {
      if (!res.headersSent) res.writeHead(500, { 'Content-Type': 'application/json' });
      if (stream) {
        sse(res, { error: { message: `spawn failed: ${err.message}` } });
        res.end();
      } else {
        res.end(JSON.stringify({ error: { message: `spawn failed: ${err.message}` } }));
      }
    });

    child.on('close', (code) => {
      const usage = result && result.usage
        ? { prompt_tokens: result.usage.inputTokens || 0, completion_tokens: result.usage.outputTokens || 0, total_tokens: (result.usage.inputTokens || 0) + (result.usage.outputTokens || 0) }
        : undefined;
      const ok = result && !result.is_error;
      if (!ok) {
        const detail = (result && result.result) || stderrBuf || `cursor-agent exited with code ${code}`;
        if (stream) {
          sse(res, { error: { message: String(detail).slice(0, 2000) } });
          res.end();
        } else {
          res.writeHead(502, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: { message: String(detail).slice(0, 2000), type: 'upstream_error' } }));
        }
        return;
      }
      if (stream) {
        // Only emit a correction when the forwarded slices actually lost text
        // (accumulated content is not a substring of the authoritative result);
        // otherwise a corrective full-text delta would itself duplicate output.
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
  });
}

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
    res.end(JSON.stringify({
      object: 'list',
      data: MODELS.map((m) => ({ id: m.id, object: 'model', created: 0, owned_by: 'cursor-cli', contextWindow: m.contextWindow, maxTokens: m.maxTokens })),
    }));
    return;
  }
  if (req.method === 'POST' && url.pathname === '/v1/chat/completions') {
    handleChat(req, res);
    return;
  }
  if (req.method === 'GET' && url.pathname === '/healthz') {
    res.writeHead(200, { 'Content-Type': 'text/plain' });
    res.end('ok');
    return;
  }
  res.writeHead(404, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ error: { message: `not found: ${req.method} ${url.pathname}` } }));
});

server.listen(PORT, HOST, () => {
  console.log(`[cursor-gateway] listening on http://${HOST}:${PORT} (agent: ${AGENT_SH}, workspace: ${WORKSPACE})`);
});

process.on('SIGINT', () => process.exit(0));
process.on('SIGTERM', () => process.exit(0));
