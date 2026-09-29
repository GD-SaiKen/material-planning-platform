import assert from 'node:assert/strict'
import { test } from 'node:test'
import { PendingMesWritePort, resolveMesWritePort } from './mes-write-port.js'
import type { MesProductionPlan } from '../mes/plan.js'

test('resolveMesWritePort defaults to pending', () => {
  const port = resolveMesWritePort()
  assert.ok(port instanceof PendingMesWritePort)
})

test('PendingMesWritePort returns pending_mes_api', async () => {
  const plan: MesProductionPlan = {
    schema: 'mes-production-plan/v1',
    planDate: '2026-09-17',
    generatedAt: '2026-09-17',
    baselineFingerprint: 'abc',
    selectedTier: 'balanced',
    lines: [],
  }
  const res = await new PendingMesWritePort().write(plan)
  assert.equal(res.writeStatus, 'pending_mes_api')
})
