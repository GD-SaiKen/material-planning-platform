import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

import { toOutreachRows } from './buyer-outreach.js'
import type { ShortRow } from '../t1/extract-orders.js'

describe('toOutreachRows', () => {
  it('maps wo, due, onlineDate and productName instead of misusing wo as needDate', () => {
    const rows: ShortRow[] = [
      {
        mat: 'MAT-1',
        name: '装饰片',
        wo: '2301-202607090001-2-3',
        need: '2026-09-03',
        due: '2026-09-10',
        productName: '客户品名A',
        def: 20,
        vendor: '明技',
      },
      {
        mat: 'MAT-1',
        name: '装饰片',
        wo: '2301-202607200001-1-1',
        need: '2026-09-04',
        due: '2026-09-11',
        productName: '客户品名B',
      },
    ]
    const out = toOutreachRows(rows, '2026-09-17')
    assert.equal(out[0].wo, '2301-202607090001-2-3')
    assert.equal(out[0].onlineDate, '2026-09-03')
    assert.equal(out[0].due, '2026-09-10')
    assert.equal(out[0].productName, '客户品名A')
    assert.equal(out[0].heldWorkOrderCount, 2)
    assert.notEqual(out[0].onlineDate, out[0].wo)
  })
})
