import { createHash } from 'node:crypto'

import { config } from '../config.js'
import { runPipelineAgentStages } from '../pipeline-agents.js'
import type { PipelineOptions, PipelineResult } from '../types.js'
import { loadJson, storePath } from '../stores/json-store.js'
import {
  applyRepliesToShortRows,
  mergeRepliesIntoBaselineMarkdown,
  parseShortRowsFromBaselineMarkdown,
  type BuyerReplyRow,
} from './buyer-reply-sheet.js'
import { loadBuyerReplyWatch, saveBuyerReplyWatch } from './buyer-reply-state.js'
import { shortRowsForBuyer } from './buyer-outreach.js'

const processedRuns = new Set<string>()

export function parseStructuredShortageReplies(text: string): BuyerReplyRow[] {
  const blocks = text.split('【欠料行回复】').slice(1)
  const rows: BuyerReplyRow[] = []
  for (const block of blocks) {
    const wo = block.match(/工单号[：:]\s*([^\n]+)/)?.[1]?.trim() ?? ''
    const mat = block.match(/欠料信息A[：:]\s*([^\n]+)/)?.[1]?.trim() ?? ''
    const replyConfirm = block.match(/回复确认[：:]\s*([^\n]+)/)?.[1]?.trim() ?? ''
    const replyContent = block.match(/回复内容[：:]\s*([^\n]+)/)?.[1]?.trim() ?? ''
    const reply = replyContent || replyConfirm
    if (!mat || !reply) continue
    rows.push({
      mat,
      wo,
      name: '',
      buyer: '',
      vendor: '',
      gap: '',
      reply,
      instruction: '',
    })
  }
  return rows
}

export function parseRepliesFromBuyerText(text: string, mats: string[]): BuyerReplyRow[] {
  const structured = parseStructuredShortageReplies(text)
  if (structured.length > 0) return structured

  const normalized = text.trim()
  if (!normalized) return []
  const lines = normalized.split(/\n+/).map(line => line.trim()).filter(Boolean)
  const rows: BuyerReplyRow[] = []
  for (const mat of mats) {
    const line = lines.find(entry => entry.includes(mat))
    if (line) {
      rows.push({
        mat,
        name: '',
        wo: '',
        buyer: '',
        vendor: '',
        gap: '',
        reply: line,
        instruction: '',
      })
    }
  }
  if (rows.length === 0 && mats.length === 1) {
    rows.push({
      mat: mats[0],
      name: '',
      wo: '',
      buyer: '',
      vendor: '',
      gap: '',
      reply: normalized,
      instruction: '',
    })
  }
  return rows
}

function resolveBuyerNameByUserId(userId: string): string | null {
  for (const [name, id] of config.buyerWorkbenchUserIds) {
    if (id === userId) return name
  }
  return null
}

export async function processBuyerSessionReply(input: {
  userId: string
  runId: string
  text: string
}, options: PipelineOptions = {}): Promise<'ok' | 'ignored' | 'duplicate'> {
  if (processedRuns.has(input.runId)) return 'duplicate'
  const buyerName = resolveBuyerNameByUserId(input.userId)
  if (!buyerName) return 'ignored'

  const last = await loadJson<PipelineResult | null>(
    storePath(config.dataDir, 'last-pipeline.json'),
    null,
  )
  if (!last?.baseline) throw new Error('last-pipeline 不存在，无法处理会话回复')

  const short = parseShortRowsFromBaselineMarkdown(last.baseline.markdown)
  const buyerShort = shortRowsForBuyer(short, buyerName)
  const mats = buyerShort.map(row => row.mat ?? row.pn ?? '').filter(Boolean)
  const structured = parseStructuredShortageReplies(input.text)
  const sheetRows = structured.length > 0
    ? structured
    : parseRepliesFromBuyerText(input.text, mats)
  if (sheetRows.every(row => !row.reply.trim())) return 'ignored'

  const mergedShort = applyRepliesToShortRows(short, sheetRows)
  const mergedMarkdown = mergeRepliesIntoBaselineMarkdown(last.baseline.markdown, mergedShort)
  const baseline = {
    ...last.baseline,
    markdown: mergedMarkdown,
    fingerprint: createHash('sha256').update(mergedMarkdown).digest('hex').slice(0, 16),
  }

  const runAt = new Date().toISOString()
  const result: PipelineResult = {
    gate: last.gate,
    baseline,
    signoffs: [],
    redTickets: last.redTickets ?? [],
    corrections: [],
  }

  console.log(`会话催办：${buyerName} 回复已合并，继续 03–06`)
  await runPipelineAgentStages(baseline, result, options, runAt)

  const state = await loadBuyerReplyWatch()
  if (state) {
    state.updatedAt = new Date().toISOString()
    await saveBuyerReplyWatch(state)
  }

  processedRuns.add(input.runId)
  return 'ok'
}

export function assertT2IntegrationKey(header: string | undefined): void {
  const expected = config.t2IntegrationKey
  if (!expected) throw new Error('T2_INTEGRATION_KEY 未配置')
  if (!header || header !== expected) throw new Error('integration_unauthorized')
}
