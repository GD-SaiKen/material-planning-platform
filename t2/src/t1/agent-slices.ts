import type { BaselinePackage } from '../types.js'
import type { KitRow, ShortRow } from './extract-orders.js'
import { formatKitRow, formatShortRow } from './baseline-markdown.js'

export interface AgentFileBundle {
  primaryName: string
  primaryContent: string
  extras: Array<{ fileName: string; content: string }>
}

function groupShortByBuyer(short: ShortRow[]): Map<string, ShortRow[]> {
  const map = new Map<string, ShortRow[]>()
  for (const row of short) {
    const buyer = row.buyer ?? '未指定采购员'
    const list = map.get(buyer) ?? []
    list.push(row)
    map.set(buyer, list)
  }
  return map
}

function safeFilePart(name: string): string {
  return name.replace(/[^\w\u4e00-\u9fa5-]+/g, '-').slice(0, 40)
}

/** 无 glob/grep 时：主文件 + 按采购员/齐套状态分片，供多次 read。 */
export function buildShortageAgentBundle(baseline: BaselinePackage, fullMarkdown: string): AgentFileBundle {
  const short = extractShortFromMarkdown(fullMarkdown)
  const byBuyer = groupShortByBuyer(short)
  const extras: Array<{ fileName: string; content: string }> = []

  for (const [buyer, rows] of byBuyer) {
    extras.push({
      fileName: `short-${safeFilePart(buyer)}.md`,
      content: `# 欠料分片 · ${buyer}\n\n${rows.map(formatShortRow).join('\n')}\n`,
    })
  }

  const index = extras.length
    ? `\n\n## 分片索引（可用 read 读取，无需 glob/grep）\n${extras.map(e => `- \`${e.fileName}\``).join('\n')}\n`
    : ''

  return {
    primaryName: 'baseline-package.md',
    primaryContent: `${fullMarkdown.trimEnd()}${index}`,
    extras,
  }
}

export function buildSchedulingAgentBundle(kitMarkdown: string, baseline: BaselinePackage): AgentFileBundle {
  const kit = baseline.kitRows ?? []
  const groups = new Map<string, KitRow[]>()
  for (const row of kit) {
    const key = row.st ?? '未知'
    const list = groups.get(key) ?? []
    list.push(row)
    groups.set(key, list)
  }

  const extras: Array<{ fileName: string; content: string }> = []
  for (const [status, rows] of groups) {
    extras.push({
      fileName: `kit-${safeFilePart(status)}.md`,
      content: `# 齐套分片 · ${status}\n\n${rows.map(formatKitRow).join('\n')}\n`,
    })
  }

  const index = extras.length
    ? `\n\n## 分片索引\n${extras.map(e => `- \`${e.fileName}\``).join('\n')}\n`
    : ''

  return {
    primaryName: 'kit-analysis.md',
    primaryContent: `${kitMarkdown.trimEnd()}${index}`,
    extras,
  }
}

function extractShortFromMarkdown(markdown: string): ShortRow[] {
  const section = markdown.match(/## 欠料台账[^\n]*\n([\s\S]*?)(?=\n## |\n*$)/)
  if (!section) return []
  const rows: ShortRow[] = []
  for (const line of section[1].split('\n')) {
    if (!line.startsWith('- ')) continue
    const buyer = line.match(/采购员 ([^|]+)/)?.[1]?.trim()
    const reply = line.match(/回复 ([^|]+)/)?.[1]?.trim()
    const mat = line.replace(/^- /, '').split('|')[0]?.trim()
    rows.push({ mat, pn: mat, buyer, reply })
  }
  return rows
}
