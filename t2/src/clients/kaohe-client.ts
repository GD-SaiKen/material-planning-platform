import type { BaselinePackage } from '../types.js'
import { config } from '../config.js'
import { buildBaselineFromV2Data } from '../t1/baseline.js'
import { extractKitAndShort } from '../t1/extract-orders.js'
import { packageLiveBaseline } from '../t1/live-baseline.js'

export interface KaoheAggregateRow {
  name: string
  value: number | null
  target: number | null
  cert?: string
}

export interface KaoheSourceFileInfo {
  path: string | null
  exists: boolean
  mtime: string | null
  rows: number | null
}

export interface KaoheSourcesResponse {
  dir: string
  master: KaoheSourceFileInfo
  mes: KaoheSourceFileInfo
  tuyin: KaoheSourceFileInfo
  qlbg: KaoheSourceFileInfo
  overlay?: boolean
}

export class KaoheSourceError extends Error {
  constructor(message: string, readonly missing: string[] = []) {
    super(message)
    this.name = 'KaoheSourceError'
  }
}

function todayIso(): string {
  return new Date().toISOString().slice(0, 10)
}

export class KaoheClient {
  constructor(private readonly baseUrl: string) {}

  async health(): Promise<boolean> {
    try {
      const res = await fetch(`${this.baseUrl}/api/health`, { signal: AbortSignal.timeout(3000) })
      const body = await res.json() as { ok?: boolean }
      return res.ok && body.ok === true
    } catch {
      return false
    }
  }

  async sources(): Promise<KaoheSourcesResponse> {
    const res = await fetch(`${this.baseUrl}/api/sources`, { signal: AbortSignal.timeout(30000) })
    if (!res.ok) throw new Error(`kaohe sources failed: ${res.status}`)
    return await res.json() as KaoheSourcesResponse
  }

  async detectDate(): Promise<string | null> {
    const res = await fetch(`${this.baseUrl}/api/detect_date`, { signal: AbortSignal.timeout(30000) })
    if (!res.ok) return null
    const body = await res.json() as { date?: string }
    return body.date ?? null
  }

  async aggregate(date: string): Promise<KaoheAggregateRow[]> {
    const res = await fetch(`${this.baseUrl}/api/aggregate?date=${date}`, { signal: AbortSignal.timeout(120000) })
    if (!res.ok) throw new Error(`kaohe aggregate failed: ${res.status}`)
    const body = await res.json() as { rows?: KaoheAggregateRow[] }
    return body.rows ?? []
  }

  private missingRequiredSources(sources: KaoheSourcesResponse): string[] {
    const missing: string[] = []
    if (!sources.master?.exists) missing.push('中宇产能表(master)')
    if (!sources.mes?.exists) missing.push('MES')
    if (!sources.tuyin?.exists) missing.push('齐套涂印V2')
    if (!sources.qlbg?.exists) missing.push('QLBG')
    return missing
  }

  async buildBaseline(fallbackDate = '2026-09-01'): Promise<BaselinePackage> {
    if (config.mock || !config.isProduction) {
      if (!(await this.health())) return buildBaselineFromV2Data(fallbackDate)
      const date = (await this.detectDate()) ?? fallbackDate
      try {
        const rows = await this.aggregate(date)
        if (rows.length === 0) return buildBaselineFromV2Data(fallbackDate)
        const base = await buildBaselineFromV2Data(date)
        base.kaoheRows = rows.map(r => ({
          name: r.name,
          value: r.value,
          target: r.target,
          doubt: r.name.includes('精机'),
        }))
        base.markdown = base.markdown.replace(
          /## 日考核 11 行（9\/1 演示口径，inbox 无实表时）[\s\S]*?(?=\n## )/,
          `## 日考核 11 行（kaohe 实算）\n${rows.map(r => `- ${r.name}: ${r.value ?? '—'} / 目标 ${r.target ?? '—'}`).join('\n')}\n\n`,
        )
        return base
      } catch {
        return buildBaselineFromV2Data(fallbackDate)
      }
    }

    const ok = await this.health()
    if (!ok) {
      throw new KaoheSourceError('kaohe 服务不可用，生产模式禁止回落 demo 快照', ['kaohe'])
    }

    const sources = await this.sources()
    const missing = this.missingRequiredSources(sources)
    if (missing.length) {
      throw new KaoheSourceError(`inbox 缺源: ${missing.join(', ')}`, missing)
    }

    const date = (await this.detectDate()) ?? todayIso()
    const rows = await this.aggregate(date)
    if (rows.length === 0) {
      throw new KaoheSourceError('kaohe 11 行实算为空', ['aggregate'])
    }

    const masterPath = sources.master.path!
    const qlbgPath = sources.qlbg.path
    const { kit, short } = await extractKitAndShort(masterPath, qlbgPath)

    return packageLiveBaseline({
      snapshotDate: date,
      kaoheRows: rows,
      kit,
      short,
      sourceNote: `- inbox: ${sources.dir}\n- master: ${masterPath}\n- mes: ${sources.mes.path}\n- tuyin: ${sources.tuyin.path}\n- qlbg: ${qlbgPath}`,
    })
  }
}
