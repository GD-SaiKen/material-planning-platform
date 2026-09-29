import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

import { loadShortageLedger } from './shortage-ledger.js'

describe('shortage ledger', () => {
  it('loads rows from last-pipeline baseline', async () => {
    const ledger = await loadShortageLedger()
    assert.ok(ledger.snapshotDate)
    assert.ok(ledger.rows.length > 0)
    const liu = ledger.rows.filter(r => r.buyer === '刘小靖')
    assert.ok(liu.length >= 2)
    assert.ok(liu.every(r => r.mat && r.wo))
  })
})
