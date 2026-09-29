import ExcelJS from 'exceljs'
import type { ShortRow } from '../t1/extract-orders.js'
import { formatShortRow } from '../t1/baseline-markdown.js'
import { createHash } from 'node:crypto'

export const BUYER_REPLY_HEADERS = [
  '料号',
  '名称',
  '工单',
  '采购员',
  '供应商',
  '缺口',
  '回复（采购员填）',
  '填写说明',
] as const

export const BUYER_REPLY_INSTRUCTION = '从微信复制供应商原文粘贴到「回复」列，勿改料号；保存后在工作空间上传新版本。'

export interface BuyerReplyRow {
  mat: string
  name: string
  wo: string
  buyer: string
  vendor: string
  gap: string
  reply: string
  instruction: string
}

export function shortRowsToBuyerSheetRows(short: ShortRow[]): BuyerReplyRow[] {
  return short.map(row => ({
    mat: row.mat ?? row.pn ?? '',
    name: row.name ?? '',
    wo: row.wo ?? '',
    buyer: row.buyer ?? '',
    vendor: row.vendor ?? '',
    gap: row.def != null ? String(row.def) : '',
    reply: row.reply?.trim() ?? '',
    instruction: BUYER_REPLY_INSTRUCTION,
  }))
}

export function parseShortRowsFromBaselineMarkdown(markdown: string): ShortRow[] {
  const section = markdown.match(/## 欠料台账[^\n]*\n([\s\S]*?)(?=\n## |\n*$)/)
  if (!section) return []
  const rows: ShortRow[] = []
  for (const line of section[1].split('\n')) {
    if (!line.startsWith('- ')) continue
    const body = line.slice(2)
    const replyMatch = body.match(/回复\s+([^|]+)/)
    const buyerMatch = body.match(/采购员\s+([^|]+)/)
    const vendorMatch = body.match(/供应商\s+([^|]+)/)
    const gapMatch = body.match(/缺口\s+(\d+)/)
    const needMatch = body.match(/上线日\s+(\d{4}-\d{2}-\d{2})/)
    const dueMatch = body.match(/交期\s+(\d{4}-\d{2}-\d{2})/)
    const productMatch = body.match(/品名\s+([^|]+)/)
    const woMatch = body.match(/\[([^\]]+)\]/)
    const beforePipe = body.split('|')[0]?.trim() ?? body
    const matPart = beforePipe.replace(/\s*\[[^\]]+\]\s*$/, '').trim()
    const mat = matPart.split(/\s+/)[0] ?? matPart
    const name = matPart.slice(mat.length).trim()
    let reply = replyMatch?.[1]?.trim() ?? ''
    if (reply === '空') reply = ''
    rows.push({
      mat,
      name: name || undefined,
      wo: woMatch?.[1],
      buyer: buyerMatch?.[1]?.trim(),
      vendor: vendorMatch?.[1]?.trim(),
      def: gapMatch ? Number(gapMatch[1]) : undefined,
      need: needMatch?.[1],
      due: dueMatch?.[1],
      productName: productMatch?.[1]?.trim(),
      reply: reply || undefined,
    })
  }
  return rows
}

export function applyRepliesToShortRows(short: ShortRow[], sheetRows: BuyerReplyRow[]): ShortRow[] {
  const keyed = sheetRows.filter(r => r.mat && r.reply?.trim())
  return short.map(row => {
    const mat = row.mat ?? row.pn ?? ''
    const wo = (row.wo ?? '').trim()
    const fromSheet = keyed.find(r => {
      if (r.mat !== mat) return false
      const sheetWo = (r.wo ?? '').trim()
      if (sheetWo) return sheetWo === wo
      return true
    })
    if (!fromSheet?.reply?.trim()) return row
    return { ...row, reply: fromSheet.reply.trim() }
  })
}

export function rebuildShortSectionMarkdown(short: ShortRow[]): string {
  return `## 欠料台账（全量 ${short.length} 行）\n${short.map(formatShortRow).join('\n')}`
}

export function mergeRepliesIntoBaselineMarkdown(markdown: string, short: ShortRow[]): string {
  const newSection = rebuildShortSectionMarkdown(short)
  if (/## 欠料台账/.test(markdown)) {
    return markdown.replace(/## 欠料台账[^\n]*\n[\s\S]*?(?=\n## |\n*$)/, newSection)
  }
  return `${markdown.trimEnd()}\n\n${newSection}\n`
}

export async function buildBuyerReplyXlsxBuffer(rows: BuyerReplyRow[]): Promise<Buffer> {
  const wb = new ExcelJS.Workbook()
  const ws = wb.addWorksheet('欠料回复')
  ws.addRow([...BUYER_REPLY_HEADERS])
  ws.getRow(1).font = { bold: true }
  for (const r of rows) {
    ws.addRow([r.mat, r.name, r.wo, r.buyer, r.vendor, r.gap, r.reply, r.instruction])
  }
  ws.getColumn(7).width = 36
  ws.getColumn(8).width = 48
  const buf = await wb.xlsx.writeBuffer()
  return Buffer.from(buf)
}

export async function parseBuyerReplyXlsx(buffer: Buffer): Promise<BuyerReplyRow[]> {
  const wb = new ExcelJS.Workbook()
  await wb.xlsx.load(buffer)
  const ws = wb.worksheets[0]
  if (!ws) return []
  const rows: BuyerReplyRow[] = []
  const headerRow = ws.getRow(1)
  const headers = headerRow.values as (string | number | undefined)[]
  let replyCol = 7
  const replyIdx = headers.findIndex(h => String(h ?? '').includes('回复'))
  if (replyIdx > 0) replyCol = replyIdx
  for (let i = 2; i <= ws.rowCount; i++) {
    const row = ws.getRow(i)
    if (!row.hasValues) continue
    const mat = String(row.getCell(1).text ?? '').trim()
    if (!mat) continue
    rows.push({
      mat,
      name: String(row.getCell(2).text ?? '').trim(),
      wo: String(row.getCell(3).text ?? '').trim(),
      buyer: String(row.getCell(4).text ?? '').trim(),
      vendor: String(row.getCell(5).text ?? '').trim(),
      gap: String(row.getCell(6).text ?? '').trim(),
      reply: String(row.getCell(replyCol).text ?? '').trim(),
      instruction: String(row.getCell(8).text ?? '').trim(),
    })
  }
  return rows
}

export function buyerReplyCoverage(sheetRows: BuyerReplyRow[]): { filled: number; total: number; complete: boolean } {
  const dataRows = sheetRows.filter(r => r.mat)
  const total = dataRows.length
  const filled = dataRows.filter(r => r.reply.length > 0).length
  return { filled, total, complete: total > 0 && filled === total }
}

export function sheetFingerprint(rows: BuyerReplyRow[]): string {
  const payload = rows.map(r => `${r.mat}|${r.reply}`).join('\n')
  return createHash('sha256').update(payload).digest('hex').slice(0, 16)
}

export function buyerReplyFileName(snapshotDate: string): string {
  return `02-欠料回复-${snapshotDate}.xlsx`
}

/** 兼容旧版无序号文件名 */
export function legacyBuyerReplyFileName(snapshotDate: string): string {
  return `欠料回复-${snapshotDate}.xlsx`
}

export function buyerReplyFileNameCandidates(snapshotDate: string): string[] {
  return [buyerReplyFileName(snapshotDate), legacyBuyerReplyFileName(snapshotDate)]
}
