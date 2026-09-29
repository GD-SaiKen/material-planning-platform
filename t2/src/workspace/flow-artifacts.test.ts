import assert from 'node:assert/strict'
import { test } from 'node:test'
import { buildBaselineFromV2Data } from '../t1/baseline.js'
import { buildMesProductionPlan } from '../mes/plan.js'
import type { DraftRecord } from '../types.js'
import {
  buildFlowIndexMd,
  buildStep01DataPrepXlsxBuffer,
  buildStep04KitXlsxBuffer,
  buildStep05PlanXlsxBuffer,
  buildStep06WritebackXlsxBuffer,
  flowArtifactFileName,
} from './flow-artifacts.js'

test('flow artifact file names are sortable with step prefix', () => {
  assert.equal(flowArtifactFileName('02', '2026-09-01'), '02-欠料回复-2026-09-01.xlsx')
  assert.match(buildFlowIndexMd('2026-09-01', {
    '01': 'done',
    '02': 'waiting_buyer',
    '03': 'pending',
    '04': 'pending',
    '05': 'pending',
    '06': 'pending',
  }), /01 数据整理/)
})

test('step 01/04/05/06 xlsx buffers are non-empty from v2 baseline', async () => {
  const baseline = await buildBaselineFromV2Data('2026-09-01')
  const b01 = await buildStep01DataPrepXlsxBuffer(baseline)
  const b04 = await buildStep04KitXlsxBuffer(baseline)
  assert.ok(b01.length > 500)
  assert.ok(b04.length > 500)

  const schedulingDraft: DraftRecord = {
    id: 'd1',
    stage: 'scheduling',
    agentId: 'scheduling-collaborator',
    aiOutput: '保守档\n平衡档\n进取档',
    status: 'adopted',
    createdAt: new Date().toISOString(),
  }
  const plan = buildMesProductionPlan(baseline, schedulingDraft)
  const b05 = await buildStep05PlanXlsxBuffer(plan, schedulingDraft.aiOutput)
  const b06 = await buildStep06WritebackXlsxBuffer({
    snapshotDate: baseline.snapshotDate,
    planPath: 'output/mes-plan/demo.json',
    planLineCount: plan.lines.length,
    mesWrite: { writeStatus: 'pending_mes_api', message: '演示未开写开关' },
  })
  assert.ok(b05.length > 200)
  assert.ok(b06.length > 200)
})
