import assert from 'node:assert/strict'
import { test } from 'node:test'
import { adoptionRate } from './metrics.js'
import type { DraftRecord } from './types.js'

function draft(status: DraftRecord['status']): DraftRecord {
  return {
    id: status,
    stage: 'shortage',
    agentId: 'shortage-collaborator',
    aiOutput: 'x',
    status,
    createdAt: '2026-09-10T00:00:00.000Z',
  }
}

test('adoptionRate ignores pending', () => {
  assert.equal(adoptionRate([draft('pending')]), null)
  assert.equal(adoptionRate([draft('adopted'), draft('rejected')]), 0.5)
  assert.equal(adoptionRate([draft('adopted'), draft('edited')]), 1)
})
