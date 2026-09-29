import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import type { BaselinePackage, DraftRecord } from '../types.js'
import type { KitRow } from '../t1/extract-orders.js'
import { config } from '../config.js'

export type PlanLineStatus = 'scheduled' | 'wait_material' | 'wait_reply'

export interface MesPlanLine {
  workOrder: string
  salesOrderLine?: string
  line: 'SP' | 'BC' | 'LP' | 'UNASSIGNED'
  suggestedStartDate: string | null
  quantity: number
  status: PlanLineStatus
  rationale: string
  sourceStep: string
}

export interface MesProductionPlan {
  schema: 'mes-production-plan/v1'
  planDate: string
  generatedAt: string
  baselineFingerprint: string
  selectedTier: 'conservative' | 'balanced' | 'aggressive'
  writeStatus?: 'pending_mes_api' | 'written' | 'failed'
  lines: MesPlanLine[]
}

const LEAD_JINGJI = 5
const LEAD_OTHER = 10

function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

function parseReplyDate(reply?: string): string | null {
  if (!reply) return null
  if (reply.toUpperCase() === 'OK') return null
  const m = reply.match(/\d{4}-\d{2}-\d{2}/)
  return m?.[0] ?? null
}

function inferLine(wo: string): MesPlanLine['line'] {
  const u = wo.toUpperCase()
  if (u.includes('SP')) return 'SP'
  if (u.includes('BC')) return 'BC'
  if (u.includes('LP')) return 'LP'
  return 'UNASSIGNED'
}

function kitLineFromRow(row: KitRow, snapshotDate: string): MesPlanLine {
  const zones = row.z ?? []
  const allOk = zones.length > 0 && zones.every(z => z.m === 'OK')
  const replyDates = zones.map(z => parseReplyDate(z.r)).filter(Boolean) as string[]
  const latestReply = replyDates.sort().at(-1)
  const qty = row.qty ?? 0
  const line = inferLine(row.wo)

  if (allOk) {
    return {
      workOrder: row.wo,
      line,
      suggestedStartDate: row.need && row.need !== '—' ? row.need : snapshotDate,
      quantity: qty,
      status: 'scheduled',
      rationale: '齐套三区已齐，按需求日上线',
      sourceStep: 'kit:all_ok',
    }
  }

  if (latestReply) {
    const lead = row.wo.includes('精机') ? LEAD_JINGJI : LEAD_OTHER
    return {
      workOrder: row.wo,
      line,
      suggestedStartDate: addDays(latestReply, lead),
      quantity: qty,
      status: 'scheduled',
      rationale: `欠料承诺 ${latestReply} + 提前期 ${lead} 天`,
      sourceStep: 'shortage:reply_date',
    }
  }

  const hasText = zones.some(z => z.m === 'TEXT' || (z.r && z.r !== 'OK'))
  return {
    workOrder: row.wo,
    line,
    suggestedStartDate: null,
    quantity: qty,
    status: hasText ? 'wait_reply' : 'wait_material',
    rationale: hasText ? '分区待回复，不得假装已排' : '待料，无可用承诺交期',
    sourceStep: hasText ? 'kit:wait_reply' : 'kit:wait_material',
  }
}

export function buildMesProductionPlan(
  baseline: BaselinePackage,
  schedulingDraft?: DraftRecord,
  tier: 'conservative' | 'balanced' | 'aggressive' = config.schedulingDefaultTier,
): MesProductionPlan {
  const kitRows = baseline.kitRows ?? []
  const snapshotDate = baseline.snapshotDate
  const validWo = new Set(baseline.orderWorkOrders ?? kitRows.map(k => k.wo))

  let lines = kitRows.map(row => kitLineFromRow(row, snapshotDate))

  if (tier === 'conservative') {
    lines = lines.filter(l => l.status === 'scheduled' && l.suggestedStartDate)
  } else if (tier === 'aggressive') {
    lines = lines.map(l => {
      if (l.status === 'scheduled' || !l.suggestedStartDate) return l
      return { ...l, suggestedStartDate: snapshotDate, rationale: `${l.rationale}；激进档假设当日可动` }
    })
  }

  lines = lines.filter(l => validWo.has(l.workOrder) && l.quantity >= 0)

  const agentNote = schedulingDraft?.humanOutput ?? schedulingDraft?.aiOutput ?? ''
  if (/平衡/.test(agentNote)) {
    tier = 'balanced'
  }

  return {
    schema: 'mes-production-plan/v1',
    planDate: snapshotDate,
    generatedAt: new Date().toISOString(),
    baselineFingerprint: baseline.fingerprint,
    selectedTier: tier,
    lines,
  }
}

function toCsv(plan: MesProductionPlan): string {
  const header = 'workOrder,line,suggestedStartDate,quantity,status,rationale,sourceStep'
  const rows = plan.lines.map(l => [
    l.workOrder,
    l.line,
    l.suggestedStartDate ?? '',
    String(l.quantity),
    l.status,
    `"${l.rationale.replace(/"/g, '""')}"`,
    l.sourceStep,
  ].join(','))
  return `${header}\n${rows.join('\n')}\n`
}

export async function writeMesProductionPlan(
  outputDir: string,
  plan: MesProductionPlan,
): Promise<{ jsonPath: string; csvPath: string }> {
  const dir = join(outputDir, 'mes-plan')
  await mkdir(dir, { recursive: true })
  const stamp = plan.generatedAt.replace(/[:.]/g, '-')
  const jsonPath = join(dir, `plan-${plan.planDate}-${stamp}.json`)
  const csvPath = join(dir, `plan-${plan.planDate}-${stamp}.csv`)
  await writeFile(jsonPath, `${JSON.stringify(plan, null, 2)}\n`, 'utf8')
  await writeFile(csvPath, toCsv(plan), 'utf8')
  return { jsonPath, csvPath }
}
