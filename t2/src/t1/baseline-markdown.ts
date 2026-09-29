import type { KitRow, KitZone, ShortRow } from './extract-orders.js'

export type { KitRow, ShortRow, KitZone }

export function classifyKitFromRows(rows: KitRow[]): { total: number; done: number; can: number; wait: number; fmt: number } {
  let done = 0
  let can = 0
  let wait = 0
  let fmt = 0
  for (const row of rows) {
    const zones = row.z ?? []
    const allOk = zones.length > 0 && zones.every(z => z.m === 'OK')
    const hasDate = zones.some(z => z.r && /^\d{4}-\d{2}-\d{2}$/.test(z.r))
    const hasText = zones.some(z => z.r && z.r !== 'OK' && !/^\d{4}-\d{2}-\d{2}$/.test(z.r))
    if (allOk) done++
    else if (hasDate) can++
    else if (hasText || zones.some(z => z.m === 'TEXT')) fmt++
    else wait++
  }
  return { done, can, wait, fmt, total: rows.length }
}

export function formatKitRow(row: KitRow): string {
  const zones = (row.z ?? [])
    .map(z => `${z.b}:${z.m}${z.r ? `(${z.r})` : ''}`)
    .join(' ')
  const qty = row.qty != null ? ` 数量 ${row.qty}` : ''
  return `- ${row.wo} 需求日 ${row.need} 状态 ${row.st ?? '—'}${qty}${zones ? ` 分区 ${zones}` : ''}`
}

export function formatShortRow(row: ShortRow): string {
  const material = row.mat ?? row.pn ?? '—'
  const name = row.name ? ` ${row.name}` : ''
  const vendor = row.vendor ? ` | 供应商 ${row.vendor}` : ''
  const gap = row.def != null ? ` | 缺口 ${row.def}` : ''
  const wo = row.wo ? ` [${row.wo}]` : ''
  const online = row.need ? ` | 上线日 ${row.need}` : ''
  const due = row.due ? ` | 交期 ${row.due}` : ''
  const product = row.productName ? ` | 品名 ${row.productName}` : ''
  return `- ${material}${name}${wo} | 采购员 ${row.buyer ?? '—'} | 回复 ${row.reply ?? '空'}${vendor}${gap}${online}${due}${product}`
}
