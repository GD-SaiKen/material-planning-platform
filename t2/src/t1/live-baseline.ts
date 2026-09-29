import { createHash } from 'node:crypto'
import type { BaselinePackage } from '../types.js'
import type { KaoheAggregateRow } from '../clients/kaohe-client.js'
import { classifyKitFromRows, formatKitRow, formatShortRow, type KitRow, type ShortRow } from './baseline-markdown.js'

export interface LiveBaselineInput {
  snapshotDate: string
  kaoheRows: KaoheAggregateRow[]
  kit: KitRow[]
  short: ShortRow[]
  sourceNote: string
}

export function buildLiveBaselineMarkdown(input: LiveBaselineInput): string {
  const summary = classifyKitFromRows(input.kit)
  return `# 基线包 ${input.snapshotDate}

## 数据整理分析（T1）
- 快照日: ${input.snapshotDate}
- 源模式: production
- ${input.sourceNote}

## 齐套摘要
- 总工单: ${summary.total}
- 已齐套: ${summary.done}
- 可排: ${summary.can}
- 待料: ${summary.wait}
- 待回复/格式异常: ${summary.fmt}

## 日考核 11 行（kaohe 实算）
${input.kaoheRows.map(r => `- ${r.name}: ${r.value ?? '—'} / 目标 ${r.target ?? '—'}${r.name.includes('精机') ? '（精机待核）' : ''}`).join('\n')}

## 欠料台账（全量 ${input.short.length} 行）
${input.short.map(formatShortRow).join('\n')}

## 齐套矩阵（全量 ${input.kit.length} 行）
${input.kit.map(formatKitRow).join('\n')}
`
}

export function packageLiveBaseline(input: LiveBaselineInput): BaselinePackage {
  const markdown = buildLiveBaselineMarkdown(input)
  const fingerprint = createHash('sha256').update(markdown).digest('hex').slice(0, 16)
  const summary = classifyKitFromRows(input.kit)
  return {
    generatedAt: new Date().toISOString(),
    snapshotDate: input.snapshotDate,
    kaoheRows: input.kaoheRows.map(r => ({
      name: r.name,
      value: r.value,
      target: r.target,
      doubt: r.name.includes('精机'),
    })),
    kitSummary: summary,
    markdown,
    fingerprint,
    orderWorkOrders: input.kit.map(k => k.wo),
    kitRows: input.kit,
  }
}
