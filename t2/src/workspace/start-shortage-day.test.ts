import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

import { startShortageDay } from './start-shortage-day.js'
import { config } from '../config.js'

describe('startShortageDay', () => {
  it('rejects workspace mismatch when configured', async () => {
    const original = config.dshWorkspaceId
    process.env.DSH_WORKSPACE_ID = 'ws-configured'
    try {
      await assert.rejects(
        () => startShortageDay({ workspaceId: 'ws-other' }),
        (err: unknown) => {
          assert.equal(typeof err === 'object' && err !== null && 'status' in err ? err.status : null, 409)
          return true
        },
      )
    } finally {
      if (original) process.env.DSH_WORKSPACE_ID = original
      else delete process.env.DSH_WORKSPACE_ID
    }
  })
})
