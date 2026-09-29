import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

import { loadV2Data, normalizeV2ShortRow } from '../t1/baseline.js'
import { toOutreachRows } from './buyer-outreach.js'
import { enrichShortRowsFromV2 } from './outreach-short-rows.js'

describe('outreach short rows', () => {
  it('刘小靖 demo rows carry wo, due, onlineDate, productName, gap', async () => {
    const data = await loadV2Data()
    const liu = data.short.filter(r => r.buyer === '刘小靖').map(normalizeV2ShortRow)
    assert.equal(liu.length, 2)
    for (const row of liu) {
      assert.ok(row.wo)
      assert.ok(row.due)
      assert.ok(row.need)
      assert.ok(row.productName)
      assert.ok(row.def && row.def > 0)
    }
    const outreach = toOutreachRows(liu, '2026-09-17')
    assert.equal(outreach[0].wo, '2301-202607290006-1-1')
    assert.equal(outreach[0].gap, '86')
    assert.equal(outreach[0].onlineDate, '2026-09-18')
    assert.equal(outreach[0].productName, '演示套装')
  })

  it('enrichShortRowsFromV2 fills columns parsed from thin markdown', async () => {
    const thin = [{
      mat: '102801-001G59',
      name: '右侧装饰片',
      buyer: '刘小靖',
      vendor: '明技',
    }]
    const enriched = await enrichShortRowsFromV2(thin)
    assert.equal(enriched[0].wo, '2301-202607290006-1-1')
    assert.equal(enriched[0].def, 86)
    assert.equal(enriched[0].need, '2026-09-18')
  })
})
