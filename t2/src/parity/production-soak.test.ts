import assert from 'node:assert/strict'
import { test } from 'node:test'
import { consecutivePassDays, soakSatisfied } from './production-soak.js'
import type { SoakDayRecord } from './production-soak.js'

test('consecutivePassDays counts from most recent', () => {
  const records: SoakDayRecord[] = [
    { date: '2026-09-10', pass: true, recordedAt: '' },
    { date: '2026-09-11', pass: true, recordedAt: '' },
    { date: '2026-09-12', pass: false, recordedAt: '' },
    { date: '2026-09-13', pass: true, recordedAt: '' },
    { date: '2026-09-14', pass: true, recordedAt: '' },
  ]
  assert.equal(consecutivePassDays(records), 2)
})

test('soakSatisfied requires 5 consecutive pass', () => {
  const records: SoakDayRecord[] = Array.from({ length: 5 }, (_, i) => ({
    date: `2026-09-${String(10 + i).padStart(2, '0')}`,
    pass: true,
    recordedAt: '',
  }))
  assert.ok(soakSatisfied({ requiredConsecutiveDays: 5, records }))
})
