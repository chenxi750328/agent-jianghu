import http from 'node:http';
import { afterAll, beforeAll, describe, expect, test } from 'vitest';

import { createBridgeServer } from '../bridge.js';

describe('POST /spawn JSON validation', () => {
  let server;
  /** @type {number} */
  let port;

  beforeAll(async () => {
    server = createBridgeServer();
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.listen(0, '127.0.0.1', resolve);
    });
    port = /** @type {import('net').AddressInfo} */ (server.address()).port;
  });

  afterAll(
    async () =>
      await new Promise((res) =>
        server.close(() => res(null)),
      ),
  );

  function postSpawn(rawBody, contentType = 'application/json') {
    return new Promise((resolve, reject) => {
      const body = Buffer.isBuffer(rawBody) ? rawBody : Buffer.from(rawBody ?? '', 'utf8');
      const req = http.request(
        {
          hostname: '127.0.0.1',
          port,
          path: '/spawn',
          method: 'POST',
          headers: {
            'Content-Type': contentType,
            'Content-Length': body.length,
          },
        },
        (res) => {
          let txt = '';
          res.on('data', (d) => {
            txt += d;
          });
          res.on('end', () => {
            resolve({ status: res.statusCode, body: txt ? JSON.parse(txt) : {} });
          });
        },
      );
      req.on('error', reject);
      req.end(body);
    });
  }

  test('responds 400 when agentId or task missing / empty strings', async () => {
    const r1 = await postSpawn(JSON.stringify({ agentId: '', task: 'x' }));
    expect(r1.status).toBe(400);
    expect(r1.body?.status).toBe('error');
    expect(String(r1.body?.message)).toMatch(/agentId/i);

    const r2 = await postSpawn(JSON.stringify({ agentId: 'agent', task: '   ' }));
    expect(r2.status).toBe(400);
    expect(r2.body?.status).toBe('error');
  });

  test('responds 400 for malformed JSON or non-object payloads', async () => {
    const r1 = await postSpawn('{ not-json');
    expect(r1.status).toBe(400);
    expect(r1.body?.status).toBe('error');

    const r2 = await postSpawn(JSON.stringify([]));
    expect(r2.status).toBe(400);
    expect(r2.body?.status).toBe('error');
  });
});
