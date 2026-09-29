import assert from 'node:assert/strict'
import { test } from 'node:test'
import { buildMesProductionPlan } from './plan.js'
import type { BaselinePackage } from '../types.js'

test('buildMesProductionPlan schedules all-ok kits on need date', () => {
  const baseline: BaselinePackage = {
    generatedAt: '2026-09-01T00:00:00.000Z',
    snapshotDate: '2026-09-17',
    fingerprint: 'abc',
    kitSummary: { total: 1, done: 1, can: 0, wait: 0, fmt: 0 },
    markdown: '',
    orderWorkOrders: ['WO-SP-001'],
    kitRows: [{
      wo: 'WO-SP-001',
      need: '2026-09-20',
      qty: 120,
      st: '齐套',
      z: [{ b: '外购', m: 'OK' }, { b: '涂装', m: 'OK' }, { b: '印刷', m: 'OK' }, { b: '组装', m: 'OK' }],
    }],
  }
  const plan = buildMesProductionPlan(baseline, undefined, 'balanced')
  assert.equal(plan.lines.length, 1)
  assert.equal(plan.lines[0].suggestedStartDate, '2026-09-20')
  assert.equal(plan.lines[0].status, 'scheduled')
})

test('buildMesProductionPlan does not fake dates for wait_reply', () => {
  const baseline: BaselinePackage = {
    generatedAt: '2026-09-01T00:00:00.000Z',
    snapshotDate: '2026-09-17',
    fingerprint: 'abc',
    kitSummary: { total: 1, done: 0, can: 0, wait: 0, fmt: 1 },
    markdown: '',
    orderWorkOrders: ['WO-002'],
    kitRows: [{
      wo: 'WO-002',
      need: '2026-09-20',
      qty: 10,
      z: [{ b: '外购', m: 'TEXT', r: '尽快' }],
    }],
  }
  const plan = buildMesProductionPlan(baseline)
  assert.equal(plan.lines[0].suggestedStartDate, null)
  assert.equal(plan.lines[0].status, 'wait_reply')
})
