/** 与 kaohe-tool/server/extractors/mes.py 一致的成品线映射与日期解析。 */

export type AssemblyLine = 'SP' | 'BC' | 'LP'

export function mapWorksite(site: unknown): AssemblyLine | '' {
  if (site == null) return ''
  const upper = String(site).toUpperCase()
  if (upper.includes('SP成品')) return 'SP'
  if (upper.includes('BC') && upper.includes('线')) return 'BC'
  if (upper.includes('LP') && upper.includes('线')) return 'LP'
  return ''
}

export function toInt(v: unknown): number | null {
  if (typeof v === 'boolean') return null
  if (typeof v === 'number' && Number.isFinite(v)) return Math.trunc(v)
  if (typeof v === 'string') {
    const s = v.trim()
    if (!s) return null
    const n = Number(s)
    if (Number.isFinite(n)) return Math.trunc(n)
  }
  return null
}

export function toIsoDate(v: unknown): string | null {
  if (v instanceof Date && !Number.isNaN(v.getTime())) {
    return v.toISOString().slice(0, 10)
  }
  if (typeof v === 'string') {
    const s = v.trim()
    for (const fmt of [/^\d{4}-\d{2}-\d{2}/, /^\d{4}\/\d{2}\/\d{2}/]) {
      const m = s.match(fmt)
      if (m) return m[0].replace(/\//g, '-').slice(0, 10)
    }
  }
  return null
}

export interface MesShiftRow {
  productionDate: string
  shift?: string
  workCenter: string
  completedQty: number
}

/** 按目标日汇总 SP/BC/LP 当班完工（与 extract_output 一致）。 */
export function aggregateShiftOutput(rows: MesShiftRow[], targetDate: string): Partial<Record<AssemblyLine, number>> {
  const result: Partial<Record<AssemblyLine, number>> = { SP: 0, BC: 0, LP: 0 }
  let found = false
  for (const row of rows) {
    if (row.productionDate !== targetDate) continue
    const dept = mapWorksite(row.workCenter)
    if (!dept) continue
    result[dept] = (result[dept] ?? 0) + row.completedQty
    found = true
  }
  return found ? result : {}
}
