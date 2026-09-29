import assert from 'node:assert/strict'
import { test } from 'node:test'
import { needsCrossWeekSignoff, scanGate } from './scan.js'
import type { BaselinePackage } from '../types.js'

const base: BaselinePackage = {
  generatedAt: '2026-09-10T00:00:00.000Z',
  snapshotDate: '2026-09-01',
  kitSummary: { total: 10, done: 5, can: 3, wait: 1, fmt: 1 },
  markdown: '# test',
  fingerprint: 'abc',
}

test('scanGate green for healthy baseline', () => {
  const r = scanGate(base)
  assert.equal(r.gate, 'green')
})

test('scanGate red when forced', () => {
  const r = scanGate(base, { forceRed: true })
  assert.equal(r.gate, 'red')
})

test('needsCrossWeekSignoff detects cross week', () => {
  assert.equal(needsCrossWeekSignoff('含跨周改期'), true)
  assert.equal(needsCrossWeekSignoff('普通排产'), false)
})
