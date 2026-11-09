import { describe, expect, test } from 'vitest';
import { createHmac } from 'node:crypto';
import {
  labelsToPriority,
  linkedOrAnchorsFromLabels,
  verifyGithubWebhookSignature,
} from '../issue-service.js';

describe('labelsToPriority', () => {
  test('maps common priority phrases', () => {
    expect(labelsToPriority([{ name: 'P1' }, { name: 'foo' }])).toBe('P1');
    expect(labelsToPriority([{ name: 'critical' }])).toBe('P0');
    expect(labelsToPriority([{ name: 'priority: low' }])).toBe('P3');
  });

  test('falls back to sorted label names', () => {
    expect(labelsToPriority([{ name: 'area-ui' }, { name: 'bug' }])).toBe('area-ui, bug');
  });

  test('empty when no labels', () => {
    expect(labelsToPriority([])).toBe('');
  });
});

describe('linkedOrAnchorsFromLabels', () => {
  test('captures OR- anchors only', () => {
    expect(
      linkedOrAnchorsFromLabels([{ name: 'OR-ISSUE-01' }, { name: 'random' }]),
    ).toEqual(['OR-ISSUE-01']);
  });
});

describe('verifyGithubWebhookSignature', () => {
  test('accepts GitHub-compatible sha256= digest', () => {
    const secret = 'dummy';
    const body = '{"zen":"anything"}';
    const hex = createHmac('sha256', secret).update(Buffer.from(body, 'utf8')).digest('hex');
    expect(verifyGithubWebhookSignature(secret, body, `sha256=${hex}`)).toBe(true);
  });

  test('rejects bad signature', () => {
    expect(verifyGithubWebhookSignature('s', '{"a":1}', 'sha256=deadbeef')).toBe(false);
  });
});
