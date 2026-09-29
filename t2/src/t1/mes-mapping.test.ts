import assert from 'node:assert/strict'
import { test } from 'node:test'
import { aggregateShiftOutput, mapWorksite } from './mes-mapping.js'

test('mapWorksite matches mes.py assembly lines', () => {
  assert.equal(mapWorksite('SP~06线SP成品6线'), 'SP')
  assert.equal(mapWorksite('BC~09线三楼装配线'), 'BC')
  assert.equal(mapWorksite('LP~01线'), 'LP')
  assert.equal(mapWorksite('注塑车间'), '')
})

test('aggregateShiftOutput sums by date', () => {
  const rows = [
    { productionDate: '2026-09-01', workCenter: 'SP~06线SP成品6线', completedQty: 100 },
    { productionDate: '2026-09-01', workCenter: 'BC~09线三楼装配线', completedQty: 20 },
    { productionDate: '2026-09-02', workCenter: 'SP~06线SP成品6线', completedQty: 50 },
  ]
  const out = aggregateShiftOutput(rows, '2026-09-01')
  assert.equal(out.SP, 100)
  assert.equal(out.BC, 20)
})
