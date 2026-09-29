import { createHash } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { config } from '../config.js'
import type { BaselinePackage } from '../types.js'
import { classifyKitFromRows, formatKitRow, formatShortRow } from './baseline-markdown.js'
import type { KitRow as V2KitRow, ShortRow as V2ShortRow } from './extract-orders.js'

type V2ShortSource = V2ShortRow & {
  on?: string
  cust?: string
}

interface V2Data {
  gen: string
  kit: V2KitRow[]
  short: V2ShortSource[]
}

export function normalizeV2ShortRow(raw: V2ShortSource): V2ShortRow {
  const mat = raw.mat ?? raw.pn
  const defRaw = raw.def
  const def = defRaw != null && defRaw !== 0 ? Math.abs(Number(defRaw)) : undefined
  return {
    mat,
    pn: raw.pn ?? mat,
    name: raw.name,
    buyer: raw.buyer,
    reply: raw.reply?.trim() ? raw.reply.trim() : undefined,
    vendor: raw.vendor,
    wo: raw.wo,
    need: raw.need ?? raw.on,
    due: raw.due,
    productName: raw.productName ?? raw.cust,
    def,
  }
}

export async function loadV2Data(): Promise<V2Data> {
  const path = join(config.repoRoot, 'demo', '.v2data.js')
  const raw = await readFile(path, 'utf8')
  const json = raw.replace(/^window\.__V2DATA__\s*=\s*/, '').replace(/;\s*$/, '')
  return JSON.parse(json) as V2Data
}

/** 9/1 演示 11 行（inbox 无实表时用；与 v5 DAY_ROW 一致） */
export const DEMO_KAOHE_ROWS: NonNullable<BaselinePackage['kaoheRows']> = [
  { name: '注塑', value: 7370, target: 7000 },
  { name: '注塑(涂装)', value: 6990, target: 7000 },
  { name: '注塑(组装)', value: 7250, target: 7000 },
  { name: '五金(压铸/冲压)', value: 7180, target: 7000 },
  { name: '精机', value: 7120, target: 6800, doubt: true },
  { name: '外采', value: 7010, target: 7000 },
  { name: '涂装', value: 7300, target: 7000 },
  { name: '印刷', value: 6800, target: 7000 },
  { name: 'SP组装', value: 5120, target: 5000 },
  { name: 'BC组装', value: 1240, target: 1400 },
  { name: 'LP组装', value: 860, target: 800 },
]

export async function buildBaselineFromV2Data(snapshotDate: string): Promise<BaselinePackage> {
  const data = await loadV2Data()
  const shortRows = data.short.map(normalizeV2ShortRow)
  const summary = classifyKitFromRows(data.kit)
  const kaoheRows = DEMO_KAOHE_ROWS.map(r => ({ ...r }))

  const sourceNote = 'demo：v2 快照 + 9/1 演示 11 行（T2_SOURCE=demo）'
  const markdown = `# 基线包 ${snapshotDate}

## 数据整理分析（T1）
- 快照日: ${snapshotDate}
- 指纹: （生成后写入 package）
- 源模式: demo
- ${sourceNote}

## 齐套摘要
- 总工单: ${summary.total}
- 已齐套: ${summary.done}
- 可排: ${summary.can}
- 待料: ${summary.wait}
- 待回复/格式异常: ${summary.fmt}

## 日考核 11 行（9/1 演示口径，inbox 无实表时）
${kaoheRows.map(r => `- ${r.name}: ${r.value ?? '—'} / 目标 ${r.target ?? '—'}${r.doubt ? '（精机待核）' : ''}`).join('\n')}

## 欠料台账（全量 ${shortRows.length} 行）
${shortRows.map(formatShortRow).join('\n')}

## 齐套矩阵（全量 ${data.kit.length} 行）
${data.kit.map(formatKitRow).join('\n')}
`

  const fingerprint = createHash('sha256').update(markdown).digest('hex').slice(0, 16)
  const markdownFinal = markdown.replace('指纹: （生成后写入 package）', `指纹: ${fingerprint}`)

  const kitRows = data.kit.map(row => ({
    wo: row.wo,
    need: row.need,
    st: row.st,
    qty: row.qty,
    z: (row.z ?? []).map(z => ({ b: z.b, m: z.m, r: z.r })),
  }))

  return {
    generatedAt: new Date().toISOString(),
    snapshotDate,
    kaoheRows,
    kitSummary: summary,
    markdown: markdownFinal,
    fingerprint,
    kitRows,
    shortRows,
    orderWorkOrders: kitRows.map(k => k.wo),
  }
}

export function buildKitAnalysisMarkdown(baseline: BaselinePackage, shortageOutput: string): string {
  return `# 齐料分析单

${baseline.markdown}

## 欠料 Agent 草稿摘要
${shortageOutput.slice(0, 2000)}
`
}
