import { loadJson, storePath } from '../stores/json-store.js'
import { config } from '../config.js'
import type { PipelineResult } from '../types.js'
import type { ShortRow } from '../t1/extract-orders.js'
import { resolveShortRowsForOutreach } from './outreach-short-rows.js'

export interface ShortageLedgerRow {
  buyer: string
  mat: string
  name: string
  wo: string
  due: string
  need: string
  productName: string
  def: number | null
  vendor: string
  reply: string
}

function toLedgerRow(row: ShortRow): ShortageLedgerRow {
  const mat = row.mat ?? row.pn ?? ''
  return {
    buyer: (row.buyer ?? '').trim(),
    mat,
    name: row.name ?? '',
    wo: row.wo ?? '',
    due: row.due ?? '',
    need: row.need ?? '',
    productName: row.productName ?? '',
    def: row.def ?? null,
    vendor: row.vendor ?? '',
    reply: row.reply ?? '',
  }
}

export async function loadShortageLedger(): Promise<{ snapshotDate: string; rows: ShortageLedgerRow[] }> {
  const last = await loadJson<PipelineResult | null>(
    storePath(config.dataDir, 'last-pipeline.json'),
    null,
  )
  if (!last?.baseline) {
    throw Object.assign(new Error('基线未生成'), { status: 409 })
  }
  const short = await resolveShortRowsForOutreach(last.baseline)
  return {
    snapshotDate: last.baseline.snapshotDate,
    rows: short.map(toLedgerRow),
  }
}
