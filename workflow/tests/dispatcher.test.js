import { describe, expect, test } from 'vitest';

import { dispatchStage } from '../dispatcher.js';

describe('dispatchStage (mock fetch)', () => {
  test('accepts mocked 200 responses with accepted status', async () => {
    const fetchImpl = async () => ({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          status: 'accepted',
          message: 'ok',
          sessionKey: 'sess-mock',
          stageSummary: '评审摘要',
        }),
    });

    const r = await dispatchStage(
      {
        workflowId: 'wf',
        stageName: 'phase',
        agentId: 'test-agent',
        action: 'do',
        context: {},
        timeoutSeconds: 5,
      },
      fetchImpl,
    );

    expect(r.ok).toBe(true);
    expect(r.status).toBe(200);
    expect(r.json?.sessionKey).toBe('sess-mock');
    expect(r.summary).toBe('评审摘要');
    expect(Array.isArray(r.functionalUnits)).toBe(false);
  });

  test('or_derived_* 在需求分析阶段附加 functionalUnits 输出要求（与 fallback or_triage 对齐）', async () => {
    let capturedBody = '';
    const fetchImpl = async (_url, opts) => {
      capturedBody = typeof opts.body === 'string' ? opts.body : '';
      return {
        ok: true,
        status: 200,
        text: async () =>
          JSON.stringify({
            status: 'accepted',
            message: 'ok',
            sessionKey: 'sess-mock',
            stageSummary: '…',
          }),
      };
    };

    await dispatchStage(
      {
        workflowId: 'or_derived_OR1_test',
        stageName: '需求分析',
        agentId: 'cursor-agent',
        action: 'clarify_or',
        context: {},
        timeoutSeconds: 5,
      },
      fetchImpl,
    );

    expect(capturedBody).toMatch(/functionalUnits/);
  });

  test('or_triage 在方案评审阶段同样附加 functionalUnits 输出要求', async () => {
    let capturedBody = '';
    const fetchImpl = async (_url, opts) => {
      capturedBody = typeof opts.body === 'string' ? opts.body : '';
      return {
        ok: true,
        status: 200,
        text: async () =>
          JSON.stringify({
            status: 'accepted',
            message: 'ok',
            sessionKey: 'sess-mock',
            stageSummary: '…',
          }),
      };
    };

    await dispatchStage(
      {
        workflowId: 'or_triage',
        stageName: '方案评审',
        agentId: 'claude-agent',
        action: 'review_design',
        context: {},
        timeoutSeconds: 5,
      },
      fetchImpl,
    );

    expect(capturedBody).toMatch(/functionalUnits/);
  });

  test('透传 functionalUnits 字段', async () => {
    const fetchImpl = async () => ({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          status: 'accepted',
          message: 'ok',
          sessionKey: 'sess-mock',
          stageSummary: '…',
          functionalUnits: [{ name: 'U1', inputs: '', outputs: '', acceptance: '' }],
        }),
    });

    const r = await dispatchStage(
      {
        workflowId: 'wf',
        stageName: 'phase',
        agentId: 'test-agent',
        action: 'do',
        context: {},
        timeoutSeconds: 5,
      },
      fetchImpl,
    );

    expect(r.ok).toBe(true);
    expect(r.functionalUnits).toHaveLength(1);
    expect(r.functionalUnits?.[0].name).toBe('U1');
  });

  test('returns ok:false when upstream HTTP fails', async () => {
    const fetchImpl = async () => ({
      ok: false,
      status: 502,
      text: async () => 'bad gateway',
    });

    const r = await dispatchStage(
      {
        workflowId: 'wf',
        stageName: 'phase',
        agentId: 'test-agent',
        action: 'do',
        timeoutSeconds: 5,
      },
      fetchImpl,
    );

    expect(r.ok).toBe(false);
    expect(r.error).toBeInstanceOf(Error);
    expect(String(r.error?.message)).toMatch(/502/);
  });

  test('returns ok:false when JSON status is not accepted', async () => {
    const fetchImpl = async () => ({
      ok: true,
      status: 200,
      text: async () =>
        JSON.stringify({
          status: 'error',
          message: 'nope',
        }),
    });

    const r = await dispatchStage(
      {
        workflowId: 'wf',
        stageName: 'phase',
        agentId: 'test-agent',
        action: 'do',
        timeoutSeconds: 5,
      },
      fetchImpl,
    );

    expect(r.ok).toBe(false);
    expect(r.error).toBeInstanceOf(Error);
    expect(String(r.error?.message)).toMatch(/not accepted/i);
  });
});
