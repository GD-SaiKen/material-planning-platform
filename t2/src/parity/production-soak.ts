import { loadJson, saveJson, storePath } from '../stores/json-store.js'
import { config } from '../config.js'

export interface SoakDayRecord {
  date: string
  pass: boolean
  note?: string
  recordedAt: string
  gate?: string
  snapshotDate?: string
}

export interface ProductionSoakLog {
  requiredConsecutiveDays: number
  records: SoakDayRecord[]
}

const REQUIRED = 5

function soakPath(): string {
  return storePath(config.dataDir, 'production-soak.json')
}

export async function loadSoakLog(): Promise<ProductionSoakLog> {
  return loadJson<ProductionSoakLog>(soakPath(), {
    requiredConsecutiveDays: REQUIRED,
    records: [],
  })
}

export async function recordSoakDay(
  date: string,
  pass: boolean,
  note?: string,
  meta?: { gate?: string; snapshotDate?: string },
): Promise<ProductionSoakLog> {
  const log = await loadSoakLog()
  const filtered = log.records.filter(r => r.date !== date)
  filtered.push({
    date,
    pass,
    note,
    recordedAt: new Date().toISOString(),
    gate: meta?.gate,
    snapshotDate: meta?.snapshotDate,
  })
  filtered.sort((a, b) => a.date.localeCompare(b.date))
  const next = { ...log, records: filtered }
  await saveJson(soakPath(), next)
  return next
}

/** 从最近一天向前数连续 pass 的工作日记录数（简化为日历日连续）。 */
export function consecutivePassDays(records: SoakDayRecord[]): number {
  const sorted = [...records].sort((a, b) => b.date.localeCompare(a.date))
  let count = 0
  for (const r of sorted) {
    if (!r.pass) break
    count++
  }
  return count
}

export function soakSatisfied(log: ProductionSoakLog): boolean {
  return consecutivePassDays(log.records) >= log.requiredConsecutiveDays
}
