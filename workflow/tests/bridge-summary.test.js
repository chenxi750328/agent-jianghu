import { describe, expect, test } from 'vitest';

import { extractStageSummary } from '../bridge.js';

describe('extractStageSummary', () => {
  test('reads result.answer', () => {
    const s = extractStageSummary({ result: { answer: '  done  ' } });
    expect(s).toBe('done');
  });

  test('joins structured message content[].text', () => {
    const s = extractStageSummary({
      result: { content: [{ type: 'text', text: 'a' }, { type: 'text', text: 'b' }] },
    });
    expect(s).toBe('a\nb');
  });

  test('parses gateway-style output.content[].text blob', () => {
    const inner = JSON.stringify({
      result: { answer: '来自内层 envelope' },
    });
    const s = extractStageSummary({
      ok: true,
      output: { content: [{ type: 'text', text: inner }] },
    });
    expect(s).toBe('来自内层 envelope');
  });

  test('falls back to stdout when envelope has no usable fields', () => {
    const s = extractStageSummary({}, '{"foo":1}\n trailing ');
    expect(s).toContain('foo');
  });

  test('超长 answer 保留尾部以便解析文末 JSON fence', () => {
    const pad = 'x'.repeat(120_000);
    const fence = '\n```json\n{"functionalUnits":[{"name":"尾块","inputs":"","outputs":"","acceptance":""}]}\n```';
    const s = extractStageSummary({ result: { answer: pad + fence } });
    expect(s).toContain('functionalUnits');
    expect(s).toContain('尾块');
    expect(Buffer.byteLength(s, 'utf8')).toBeLessThanOrEqual(52 * 1024);
  });
});
