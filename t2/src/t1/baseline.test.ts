import assert from 'node:assert/strict'
import { test } from 'node:test'
import { buildMesProductionPlan } from '../mes/plan.js'
import { buildBaselineFromV2Data, loadV2Data } from './baseline.js'

test('buildBaselineFromV2Data loads 9/1 snapshot with full v2 rows', async () => {
  const data = await loadV2Data()
  const baseline = await buildBaselineFromV2Data('2026-09-01')
  assert.equal(baseline.snapshotDate, '2026-09-01')
  assert.equal(baseline.kitSummary.total, data.kit.length)
  assert.ok(baseline.fingerprint.length >= 8)
  assert.match(baseline.markdown, /基线包/)
  assert.match(baseline.markdown, /数据整理分析（T1）/)
  assert.equal(baseline.kaoheRows?.length, 11)
  assert.match(baseline.markdown, new RegExp(`欠料台账（全量 ${data.short.length} 行）`))
  assert.match(baseline.markdown, new RegExp(`齐套矩阵（全量 ${data.kit.length} 行）`))
  assert.doesNotMatch(baseline.markdown, /欠料样例/)
  assert.doesNotMatch(baseline.markdown, /齐套矩阵样例/)
})

test('buildBaselineFromV2Data fills kitRows for mes-plan', async () => {
  const data = await loadV2Data()
  const baseline = await buildBaselineFromV2Data('2026-09-01')
  assert.equal(baseline.kitRows?.length, data.kit.length)
  assert.equal(baseline.orderWorkOrders?.length, data.kit.length)
  const plan = buildMesProductionPlan(baseline, undefined, 'balanced')
  assert.ok(plan.lines.length > 0, 'mes-plan lines should not be empty for v2 baseline')
})

test('v2 demo short includes two 刘小靖 rows', async () => {
  const data = await loadV2Data()
  const rows = data.short.filter(r => r.buyer === '刘小靖')
  assert.equal(rows.length, 2)
  assert.ok(rows.every(r => (r.mat ?? r.pn) && r.name))
  const baseline = await buildBaselineFromV2Data('2026-09-01')
  assert.match(baseline.markdown, /采购员 刘小靖/)
  assert.equal(baseline.shortRows?.length, data.short.length)
  const liu = baseline.shortRows?.filter(r => r.buyer === '刘小靖') ?? []
  assert.ok(liu.every(r => r.wo && r.due && r.need && r.productName && r.def))
})
