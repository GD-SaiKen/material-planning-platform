import assert from 'node:assert/strict'
import { test } from 'node:test'
import { buildShortageAgentBundle } from './agent-slices.js'
import type { BaselinePackage } from '../types.js'

test('buildShortageAgentBundle adds slice index without glob', () => {
  const baseline: BaselinePackage = {
    generatedAt: '2026-09-01',
    snapshotDate: '2026-09-17',
    fingerprint: 'x',
    kitSummary: { total: 0, done: 0, can: 0, wait: 0, fmt: 0 },
    markdown: '',
  }
  const md = `# 基线\n\n## 欠料台账（全量 2 行）\n- MAT1 | 采购员 朱金花 | 回复 2026-09-12\n- MAT2 | 采购员 李贤丽 | 回复 OK\n`
  const bundle = buildShortageAgentBundle(baseline, md)
  assert.match(bundle.primaryContent, /分片索引/)
  assert.equal(bundle.extras.length, 2)
  assert.ok(bundle.extras.some(f => f.fileName.includes('朱金花')))
})
