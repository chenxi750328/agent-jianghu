import { describe, expect, test } from 'vitest';

import {
  DECOMPOSITION_SOURCE_STAGES,
  bumpFeatureCounterIfBehind,
  collectFeatureUnitsFromStageOutputs,
  extractBulletFeatureNames,
  extractFeatureUnits,
  extractJsonFenceFeatureUnits,
  isOrTriageFeatureSourceWorkflow,
  maxFeatSerialInFeatureList,
  mergeAppendFeaturesList,
  mergeStageSummaries,
  normalizeJsonFeaturePayload,
  pickPrimaryTitle,
} from '../feature-generator.js';

describe('maxFeatSerialInFeatureList / bumpFeatureCounterIfBehind', () => {
  test('解析数组中 feat 序号最大值', () => {
    expect(maxFeatSerialInFeatureList([])).toBe(0);
    expect(maxFeatSerialInFeatureList([{ id: 'feat-9' }, { id: 'x' }, { id: 'Feat-101' }])).toBe(101);
  });

  test('counter 落后时回填至最大序号', async () => {
    const fk = 'workflow:features';
    const ck = 'workflow:feature_counter';
    const redis = {
      store:/** @type {Record<string,string|null>} */ ({ [fk]: JSON.stringify([{ id: 'feat-51', name: 'x' }]), [ck]: '40' }),
      get(k) {
        const v = this.store[k];
        return Promise.resolve(v == null ? null : v);
      },
      set(k, v) {
        this.store[k] = typeof v === 'string' ? v : String(v);
        return Promise.resolve('OK');
      },
    };
    const r = await bumpFeatureCounterIfBehind(redis, { featuresKey: fk, counterKey: ck });
    expect(r.ok).toBe(true);
    expect(r.bumped).toBe(true);
    expect(Number(redis.store[ck])).toBe(51);
  });

  test('counter 已领先时不修改', async () => {
    const fk = 'workflow:features';
    const ck = 'workflow:feature_counter';
    const redis = {
      store: { [fk]: JSON.stringify([{ id: 'feat-10' }]), [ck]: '99' },
      get(k) {
        const v = this.store[k];
        return Promise.resolve(v == null ? null : v);
      },
      set() {
        throw new Error('should not set');
      },
    };
    const r = await bumpFeatureCounterIfBehind(redis, { featuresKey: fk, counterKey: ck });
    expect(r.skipped).toBe(true);
  });
});
describe('isOrTriageFeatureSourceWorkflow', () => {
  test('认 or_triage 与 or_derived_ 前缀', () => {
    expect(isOrTriageFeatureSourceWorkflow('or_triage')).toBe(true);
    expect(isOrTriageFeatureSourceWorkflow('or_derived_OR1.1_0_x')).toBe(true);
    expect(isOrTriageFeatureSourceWorkflow('ag_health_monitor')).toBe(false);
    expect(isOrTriageFeatureSourceWorkflow('')).toBe(false);
  });
});

/** 最小 ioredis mock：支持 watch + get + multi().set().exec() 乐观锁语义 */
class MockRedisFeatures {
  /**
   * @param {string | null} initial
   */
  constructor(initial = null) {
    this.data = initial;
    /** @type {number} 前 N 次 MULTI exec 返回 null（模拟 WATCH 冲突） */
    this.failExecCount = 0;
  }
  watch() {
    return Promise.resolve('OK');
  }
  unwatch() {
    return Promise.resolve('OK');
  }
  get() {
    return Promise.resolve(this.data);
  }
  multi() {
    const outer = this;
    let pendingVal;
    const chain = {
      set(_k, v) {
        pendingVal = v;
        return chain;
      },
      exec() {
        if (outer.failExecCount > 0) {
          outer.failExecCount--;
          return Promise.resolve(null);
        }
        outer.data = pendingVal;
        return Promise.resolve([['OK']]);
      },
    };
    return chain;
  }
}

describe('mergeStageSummaries', () => {
  test('只拼接需求分解相关阶段 summary，不包含需求评审', () => {
    const outs = [
      { stage: '需求评审', agent: 'a', summary: '评审段落' },
      { stage: '需求分析', agent: 'b', summary: '- 拆分点 A\n- 拆分点 B' },
      { stage: '方案评审', agent: 'c', summary: '{"x":1}' },
    ];
    const m = mergeStageSummaries(outs, DECOMPOSITION_SOURCE_STAGES);
    expect(m).not.toContain('评审段落');
    expect(m).toContain('[需求分析]');
    expect(m).toContain('[方案评审]');
    expect(DECOMPOSITION_SOURCE_STAGES).toContain('设计拆解');
  });
});

describe('extractJsonFenceFeatureUnits', () => {
  test('解析 fenced JSON 数组', () => {
    const raw = `
前导
\`\`\`json
[
  { "name": "FU-登录", "inputs": "表单", "outputs": "令牌", "acceptance": "200" }
]
\`\`\`
`;
    expect(extractJsonFenceFeatureUnits(raw)).toEqual([
      { name: 'FU-登录', inputs: '表单', outputs: '令牌', acceptance: '200' },
    ]);
  });

  test('解析 functionalUnits 包装', () => {
    const raw = `\`\`\`json
{"functionalUnits":[{"name":"A","验收":"done"}]}
\`\`\``;
    expect(extractJsonFenceFeatureUnits(raw)).toEqual([
      { name: 'A', inputs: '', outputs: '', acceptance: 'done' },
    ]);
  });

  test('多段 fence 时取最后一次可解析的功能单元', () => {
    const raw = `
\`\`\`json
[{"name":"先出现","inputs":"","outputs":"","acceptance":""}]
\`\`\`
后文
\`\`\`json
{"functionalUnits":[{"name":"后出现","inputs":"i","outputs":"o","acceptance":"a"}]}
\`\`\`
`;
    expect(extractJsonFenceFeatureUnits(raw)).toEqual([
      { name: '后出现', inputs: 'i', outputs: 'o', acceptance: 'a' },
    ]);
  });
});

describe('normalizeJsonFeaturePayload', () => {
  test('中英文键名归一', () => {
    expect(
      normalizeJsonFeaturePayload({ 名称: 'x', 输入: 'i', 输出: 'o', 验收标准: 'ac' }),
    ).toEqual({ name: 'x', inputs: 'i', outputs: 'o', acceptance: 'ac' });
    expect(normalizeJsonFeaturePayload({ foo: 'bar' })).toBe(null);
  });
});

describe('extractBulletFeatureNames', () => {
  test('只在「分解」章节下抓 bullets', () => {
    const t = `
## 需求分解

- Alpha 组件
- \`Beta\` 网关

## 附录

- 不要被摘走
`;
    expect(extractBulletFeatureNames(t).sort()).toEqual(['Alpha 组件', 'Beta 网关'].sort());
  });
});

describe('collectFeatureUnitsFromStageOutputs', () => {
  test('条目上 functionalUnits 优先于合并文本里的 bullets（避免抄袭标题列表）', () => {
    const outs = [
      {
        stage: '需求分析',
        agent: 'cursor-agent',
        summary: `
## 需求分解

- Markdown 备选不该被用上
`,
        functionalUnits: [
          { name: '结构化条目', inputs: 'i', outputs: 'o', acceptance: 'ac' },
        ],
      },
    ];
    expect(collectFeatureUnitsFromStageOutputs(outs)).toEqual([
      { name: '结构化条目', inputs: 'i', outputs: 'o', acceptance: 'ac' },
    ]);
  });

  test('若无 functionalUnits 则退回 fenced / bullet 链路', () => {
    const outs = [
      {
        stage: '方案评审',
        agent: 'claude-agent',
        summary:
          '前文\n```json\n[{"name":"仅摘要条目","inputs":"i","outputs":"o","acceptance":"a"}]\n```',
      },
    ];
    expect(collectFeatureUnitsFromStageOutputs(outs)).toEqual([
      { name: '仅摘要条目', inputs: 'i', outputs: 'o', acceptance: 'a' },
    ]);
  });

  test('summary 为裸 JSON 对象（无 fence）时也能收集功能单元', () => {
    const outs = [
      {
        stage: '需求分析',
        agent: 'cursor-agent',
        summary: JSON.stringify({
          functionalUnits: [{ name: '裸 JSON', inputs: 'i', outputs: 'o', acceptance: 'a' }],
        }),
      },
    ];
    expect(collectFeatureUnitsFromStageOutputs(outs)).toEqual([
      { name: '裸 JSON', inputs: 'i', outputs: 'o', acceptance: 'a' },
    ]);
  });
});

describe('extractFeatureUnits', () => {
  test('结构化优先于 bullets', () => {
    const t = `\`\`\`json
[{"name":"JSON条目","inputs":"","outputs":"","acceptance":""}]
\`\`\`
## 拆解
- Markdown 备选
`;
    const u = extractFeatureUnits(t);
    expect(u).toHaveLength(1);
    expect(u[0].name).toBe('JSON条目');
  });
});

describe('pickPrimaryTitle（展示用遗留）', () => {
  test('仍能对 OR 正文取标题', () => {
    expect(pickPrimaryTitle('## 需求正文\n首期要做登录')).toContain('首期');
  });
});

describe('mergeAppendFeaturesList', () => {
  test('空 Redis 写入纯新数组（解析 + 追加语义）', async () => {
    const redis = new MockRedisFeatures(null);
    const key = 'workflow:features';
    const r = await mergeAppendFeaturesList(redis, key, [{ id: 'feat-1' }], { maxRetries: 5 });
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.merged).toEqual([{ id: 'feat-1' }]);
    expect(JSON.parse(redis.data)).toEqual([{ id: 'feat-1' }]);
  });

  test('已有 JSON 数组时在原数组末尾追加', async () => {
    const redis = new MockRedisFeatures(JSON.stringify([{ id: 'a', name: '旧' }]));
    const r = await mergeAppendFeaturesList(redis, 'k', [{ id: 'b' }], { maxRetries: 5 });
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.merged).toEqual([{ id: 'a', name: '旧' }, { id: 'b' }]);
  });

  test('现有值非法 JSON 时不覆盖并返回 corrupt_existing_features', async () => {
    const redis = new MockRedisFeatures('{');
    const r = await mergeAppendFeaturesList(redis, 'k', [{ id: 'x' }], { maxRetries: 3 });
    expect(r).toEqual({ ok: false, reason: 'corrupt_existing_features' });
    expect(redis.data).toBe('{');
  });

  test('现有 JSON 非数组时不覆盖', async () => {
    const redis = new MockRedisFeatures('{}');
    const r = await mergeAppendFeaturesList(redis, 'k', [{ id: 'x' }], { maxRetries: 3 });
    expect(r).toEqual({ ok: false, reason: 'features_not_array' });
    expect(redis.data).toBe('{}');
  });

  test('EXEC 冲突时重试并最终合并成功', async () => {
    const redis = new MockRedisFeatures(JSON.stringify([{ k: 0 }]));
    redis.failExecCount = 2;
    const r = await mergeAppendFeaturesList(redis, 'workflow:features', [{ k: 1 }], { maxRetries: 10 });
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(JSON.parse(redis.data)).toEqual([{ k: 0 }, { k: 1 }]);
  });

  test('newItems 为空时不读不写', async () => {
    const redis = new MockRedisFeatures(JSON.stringify([1, 2]));
    const r = await mergeAppendFeaturesList(redis, 'k', []);
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect(r.merged).toEqual([]);
    expect(JSON.parse(redis.data)).toEqual([1, 2]);
  });
});
