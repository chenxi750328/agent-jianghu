import { describe, expect, test } from 'vitest';

import { appendStageOutput } from '../engine.js';

describe('appendStageOutput', () => {
  test('starts empty stageOutputs array', () => {
    const c = appendStageOutput(
      { triggerEvent: { text: 'OR' } },
      { stage: '需求评审', agent: 'claude-agent', summary: '通过' },
    );
    expect(c.triggerEvent?.text).toBe('OR');
    expect(Array.isArray(c.stageOutputs)).toBe(true);
    expect(c.stageOutputs).toHaveLength(1);
    expect(c.stageOutputs?.[0]).toEqual({
      stage: '需求评审',
      agent: 'claude-agent',
      summary: '通过',
    });
  });

  test('chains multiple stages immutably from prior context', () => {
    const first = appendStageOutput({ triggerEvent: { text: 'x' } }, {
      stage: 'A',
      agent: 'a1',
      summary: 'sa',
    });
    const second = appendStageOutput(first, { stage: 'B', agent: 'a2', summary: 'sb' });
    expect(first.stageOutputs).toHaveLength(1);
    expect(second.stageOutputs).toHaveLength(2);
    expect(second.stageOutputs?.[1].summary).toBe('sb');
  });

  test('保留 functionalUnits 在 stageOutputs 行上', () => {
    const c = appendStageOutput({ triggerEvent: { text: 'OR' } }, {
      stage: '需求分析',
      agent: 'cursor-agent',
      summary: '…',
      functionalUnits: [{ name: 'U1' }],
    });
    expect(c.stageOutputs?.[0]).toMatchObject({
      stage: '需求分析',
      summary: '…',
      functionalUnits: [{ name: 'U1' }],
    });
  });
});
