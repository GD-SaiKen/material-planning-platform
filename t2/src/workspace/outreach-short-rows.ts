import { config } from '../config.js'
import { loadV2Data, normalizeV2ShortRow } from '../t1/baseline.js'
import type { ShortRow } from '../t1/extract-orders.js'
import type { BaselinePackage } from '../types.js'
import { parseShortRowsFromBaselineMarkdown } from './buyer-reply-sheet.js'

function mergeShortRow(base: ShortRow, patch: ShortRow): ShortRow {
  return {
    ...base,
    wo: base.wo ?? patch.wo,
    need: base.need ?? patch.need,
    due: base.due ?? patch.due,
    productName: base.productName ?? patch.productName,
    def: base.def ?? patch.def,
    vendor: base.vendor ?? patch.vendor,
    name: base.name ?? patch.name,
    buyer: base.buyer ?? patch.buyer,
    reply: base.reply ?? patch.reply,
  }
}

export async function enrichShortRowsFromV2(short: ShortRow[]): Promise<ShortRow[]> {
  const data = await loadV2Data()
  const byMat = new Map<string, ShortRow>()
  for (const raw of data.short) {
    const row = normalizeV2ShortRow(raw)
    const key = (row.mat ?? row.pn ?? '').trim()
    if (key) byMat.set(key, row)
  }
  return short.map(row => {
    const key = (row.mat ?? row.pn ?? '').trim()
    const fromV2 = key ? byMat.get(key) : undefined
    return fromV2 ? mergeShortRow(row, fromV2) : row
  })
}

export async function resolveShortRowsForOutreach(baseline: BaselinePackage): Promise<ShortRow[]> {
  let short = baseline.shortRows?.length
    ? baseline.shortRows
    : parseShortRowsFromBaselineMarkdown(baseline.markdown)
  if (config.sourceMode === 'demo') {
    short = await enrichShortRowsFromV2(short)
  }
  return short
}
