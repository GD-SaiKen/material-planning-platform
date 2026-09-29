import ExcelJS from 'exceljs'
import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { config } from '../config.js'
import type { BaselinePackage } from '../types.js'
import type { KitRow } from '../t1/extract-orders.js'
import { classifyKitFromRows } from '../t1/baseline-markdown.js'
import {
  buildBuyerReplyXlsxBuffer,
  parseShortRowsFromBaselineMarkdown,
  shortRowsToBuyerSheetRows,
} from './buyer-reply-sheet.js'
import { DshWorkspaceClient } from './dsh-workspace-client.js'
import type { MesProductionPlan } from '../mes/plan.js'
import type { MesWriteResult } from '../t1/mes-write-port.js'

export const XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
const MD_MIME = 'text/markdown; charset=utf-8'

export type FlowStepKey = '01' | '02' | '03' | '04' | '05' | '06'

export type FlowStepStatus = 'done' | 'waiting_buyer' | 'pending' | 'skipped'

export function flowArtifactFileName(step: '00' | FlowStepKey, snapshotDate: string): string {
  const names: Record<'00' | FlowStepKey, string> = {
    '00': `00-流程索引-${snapshotDate}.md`,
    '01': `01-数据整理-${snapshotDate}.xlsx`,
    '02': `02-欠料回复-${snapshotDate}.xlsx`,
    '03': `03-欠料协同-${snapshotDate}.xlsx`,
    '04': `04-齐料判断-${snapshotDate}.xlsx`,
    '05': `05-排产计划-${snapshotDate}.xlsx`,
    '06': `06-反写回执-${snapshotDate}.xlsx`,
  }
  return names[step]
}

function kitBucket(row: KitRow): '已齐套' | '可排' | '待料' | '待回复' {
  const zones = row.z ?? []
  const allOk = zones.length > 0 && zones.every(z => z.m === 'OK')
  const hasDate = zones.some(z => z.r && /^\d{4}-\d{2}-\d{2}$/.test(z.r))
  const hasText = zones.some(z => z.r && z.r !== 'OK' && !/^\d{4}-\d{2}-\d{2}$/.test(z.r))
  if (allOk) return '已齐套'
  if (hasDate) return '可排'
  if (hasText || zones.some(z => z.m === 'TEXT')) return '待回复'
  return '待料'
}

function writeTable(ws: ExcelJS.Worksheet, headers: string[], rows: (string | number)[][]): void {
  ws.addRow(headers)
  ws.getRow(1).font = { bold: true }
  for (const row of rows) ws.addRow(row)
}

async function workbookToBuffer(wb: ExcelJS.Workbook): Promise<Buffer> {
  const buf = await wb.xlsx.writeBuffer()
  return Buffer.from(buf)
}

function resolveKitRows(baseline: BaselinePackage): KitRow[] {
  return baseline.kitRows ?? []
}

export async function buildStep01DataPrepXlsxBuffer(baseline: BaselinePackage): Promise<Buffer> {
  const wb = new ExcelJS.Workbook()
  const short = parseShortRowsFromBaselineMarkdown(baseline.markdown)
  const kitRows = resolveKitRows(baseline)
  const kaohe = baseline.kaoheRows ?? []

  const wsInfo = wb.addWorksheet('说明')
  writeTable(wsInfo, ['项', '值'], [
    ['快照日', baseline.snapshotDate],
    ['基线指纹', baseline.fingerprint],
    ['生成时间', baseline.generatedAt],
    ['步骤', '01 数据整理（T1）'],
    ['说明', '程序从基线包导出，供演示留痕；不含采购员填写内容。'],
  ])

  const wsKaohe = wb.addWorksheet('日考核11行')
  writeTable(
    wsKaohe,
    ['指标', '当日值', '目标', '待核'],
    kaohe.map(r => [r.name, r.value ?? '', r.target ?? '', r.doubt ? '是' : '']),
  )

  const ks = baseline.kitSummary
  const wsKitSum = wb.addWorksheet('齐套摘要')
  writeTable(wsKitSum, ['指标', '数量'], [
    ['总工单', ks.total],
    ['已齐套', ks.done],
    ['可排', ks.can],
    ['待料', ks.wait],
    ['待回复/格式异常', ks.fmt],
  ])

  const wsShort = wb.addWorksheet('欠料台账')
  writeTable(
    wsShort,
    ['料号', '名称', '工单', '采购员', '供应商', '缺口', '回复'],
    short.map(r => [
      r.mat ?? r.pn ?? '',
      r.name ?? '',
      r.wo ?? '',
      r.buyer ?? '',
      r.vendor ?? '',
      r.def ?? '',
      r.reply ?? '',
    ]),
  )

  const wsKit = wb.addWorksheet('齐套矩阵')
  writeTable(
    wsKit,
    ['工单', '需求日', '状态', '数量', '分区摘要', '归类'],
    kitRows.map(row => {
      const zones = (row.z ?? []).map(z => `${z.b}:${z.m}${z.r ? `(${z.r})` : ''}`).join(' ')
      return [row.wo, row.need, row.st ?? '', row.qty ?? '', zones, kitBucket(row)]
    }),
  )

  return workbookToBuffer(wb)
}

export async function buildStep02BuyerReplyXlsxBuffer(baseline: BaselinePackage): Promise<Buffer> {
  const short = parseShortRowsFromBaselineMarkdown(baseline.markdown)
  const sheetRows = shortRowsToBuyerSheetRows(short.map(r => ({ ...r, reply: undefined })))
  return buildBuyerReplyXlsxBuffer(sheetRows)
}

function urgeLevel(gap: number | undefined, hasReply: boolean): string {
  if (hasReply) return '已回复'
  const g = gap ?? 0
  if (g >= 100) return 'P0-当日催办'
  if (g >= 50) return 'P1-次日跟进'
  return 'P2-常规跟进'
}

export async function buildStep03ShortageXlsxBuffer(
  baseline: BaselinePackage,
  agentOutput: string,
): Promise<Buffer> {
  const wb = new ExcelJS.Workbook()
  const short = parseShortRowsFromBaselineMarkdown(baseline.markdown)
  const ks = baseline.kitSummary

  const wsPending = wb.addWorksheet('待填与回复')
  writeTable(
    wsPending,
    ['料号', '采购员', '缺口', '回复', '语义占位'],
    short.map(r => [
      r.mat ?? r.pn ?? '',
      r.buyer ?? '',
      r.def ?? '',
      r.reply ?? '',
      r.reply ? '已粘贴微信原文（待欠料 Skill 解读）' : '',
    ]),
  )

  const wsUrge = wb.addWorksheet('催办分级')
  writeTable(
    wsUrge,
    ['料号', '缺口', '回复', '分级规则'],
    short.map(r => [
      r.mat ?? r.pn ?? '',
      r.def ?? '',
      r.reply ?? '',
      urgeLevel(r.def, Boolean(r.reply?.trim())),
    ]),
  )

  const wsPrep = wb.addWorksheet('备料倒推')
  writeTable(
    wsPrep,
    ['工单', '料号', '需求日占位', '说明'],
    short.filter(r => r.wo).map(r => [r.wo ?? '', r.mat ?? r.pn ?? '', '', '按工单需求日倒推备料（规则表）']),
  )

  const wsFive = wb.addWorksheet('齐料五数')
  writeTable(wsFive, ['指标', '数量'], [
    ['总工单', ks.total],
    ['已齐套', ks.done],
    ['可排', ks.can],
    ['待料', ks.wait],
    ['待回复/格式异常', ks.fmt],
  ])

  const wsAgent = wb.addWorksheet('Agent原文')
  wsAgent.addRow(['欠料协同 Agent 输出'])
  wsAgent.getRow(1).font = { bold: true }
  for (const line of agentOutput.split('\n')) {
    wsAgent.addRow([line])
  }
  wsAgent.getColumn(1).width = 100

  return workbookToBuffer(wb)
}

export async function buildStep04KitXlsxBuffer(baseline: BaselinePackage): Promise<Buffer> {
  const wb = new ExcelJS.Workbook()
  const kitRows = resolveKitRows(baseline)
  const summary = classifyKitFromRows(kitRows)

  const wsSum = wb.addWorksheet('摘要')
  writeTable(wsSum, ['指标', '数量'], [
    ['总工单', summary.total],
    ['已齐套', summary.done],
    ['可排', summary.can],
    ['待料', summary.wait],
    ['待回复/格式异常', summary.fmt],
  ])

  const wsDone = wb.addWorksheet('已齐套区')
  const wsCan = wb.addWorksheet('可排区')
  const wsWait = wb.addWorksheet('待料区')
  const headers = ['工单', '需求日', '状态', '数量', '分区', '归类']
  for (const ws of [wsDone, wsCan, wsWait]) writeTable(ws, headers, [])

  const buckets: Record<string, (string | number)[][]> = { 已齐套: [], 可排: [], 待料: [], 待回复: [] }
  for (const row of kitRows) {
    const bucket = kitBucket(row)
    const zones = (row.z ?? []).map(z => `${z.b}:${z.m}${z.r ? `(${z.r})` : ''}`).join(' ')
    const line = [row.wo, row.need, row.st ?? '', row.qty ?? '', zones, bucket]
    if (bucket === '已齐套') buckets['已齐套'].push(line)
    else if (bucket === '可排') buckets['可排'].push(line)
    else if (bucket === '待料') buckets['待料'].push(line)
    else buckets['待回复'].push(line)
  }
  for (const row of buckets['已齐套']) wsDone.addRow(row)
  for (const row of buckets['可排']) wsCan.addRow(row)
  for (const row of buckets['待料']) wsWait.addRow(row)
  const wsFmt = wb.addWorksheet('待回复区')
  writeTable(wsFmt, headers, buckets['待回复'])

  return workbookToBuffer(wb)
}

export async function buildStep05PlanXlsxBuffer(
  plan: MesProductionPlan,
  schedulingAgentOutput: string,
): Promise<Buffer> {
  const wb = new ExcelJS.Workbook()
  const wsPlan = wb.addWorksheet('MES计划行')
  writeTable(
    wsPlan,
    ['工单', '线体', '建议开工', '数量', '状态', '依据', '来源步骤'],
    plan.lines.map(l => [
      l.workOrder,
      l.line,
      l.suggestedStartDate ?? '',
      l.quantity,
      l.status,
      l.rationale,
      l.sourceStep,
    ]),
  )

  const wsMeta = wb.addWorksheet('计划元数据')
  writeTable(wsMeta, ['项', '值'], [
    ['计划日', plan.planDate],
    ['生成时间', plan.generatedAt],
    ['选用档位', plan.selectedTier],
    ['writeStatus', plan.writeStatus ?? ''],
    ['基线指纹', plan.baselineFingerprint],
  ])

  const wsAgent = wb.addWorksheet('Agent三档原文')
  wsAgent.addRow(['排产 Agent 输出（含三档候选解读）'])
  wsAgent.getRow(1).font = { bold: true }
  for (const line of schedulingAgentOutput.split('\n')) wsAgent.addRow([line])
  wsAgent.getColumn(1).width = 100

  return workbookToBuffer(wb)
}

export async function buildStep06WritebackXlsxBuffer(input: {
  snapshotDate: string
  planPath: string
  planLineCount: number
  mesWrite: MesWriteResult
}): Promise<Buffer> {
  const wb = new ExcelJS.Workbook()
  const ws = wb.addWorksheet('反写回执')
  writeTable(ws, ['项', '值'], [
    ['快照日', input.snapshotDate],
    ['writeStatus', input.mesWrite.writeStatus],
    ['计划路径', input.planPath],
    ['计划行数', input.planLineCount],
    ['说明', input.mesWrite.message],
    ['MES工单', input.mesWrite.mesOrderIds?.join(', ') ?? ''],
  ])
  return workbookToBuffer(wb)
}

export function buildFlowIndexMd(
  snapshotDate: string,
  statuses: Record<FlowStepKey, FlowStepStatus>,
): string {
  const lines = [
    `# 六步流程索引 · ${snapshotDate}`,
    '',
    '| 步骤 | 文件 | 状态 |',
    '|------|------|------|',
  ]
  const labels: Record<FlowStepKey, string> = {
    '01': '数据整理',
    '02': '采购回复',
    '03': '欠料协同',
    '04': '齐料判断',
    '05': '排产计划',
    '06': '反写',
  }
  for (const step of ['01', '02', '03', '04', '05', '06'] as FlowStepKey[]) {
    lines.push(`| ${step} ${labels[step]} | \`${flowArtifactFileName(step, snapshotDate)}\` | ${statuses[step]} |`)
  }
  lines.push('', '> T2 自动生成，便于演示口播与留痕。')
  return lines.join('\n')
}

export function localFlowArtifactsDir(snapshotDate: string): string {
  return join(config.dataDir, 'flow-artifacts', snapshotDate)
}

export async function saveLocalFlowArtifact(
  snapshotDate: string,
  fileName: string,
  bytes: Buffer | string,
): Promise<string> {
  const dir = localFlowArtifactsDir(snapshotDate)
  await mkdir(dir, { recursive: true })
  const path = join(dir, fileName)
  await writeFile(path, bytes)
  return path
}

export async function upsertWorkspaceFile(
  client: DshWorkspaceClient,
  workspaceId: string,
  fileName: string,
  bytes: Buffer,
  mimeType: string,
  note?: string,
): Promise<void> {
  const match = (await client.listFiles(workspaceId, fileName)).find(f => f.name === fileName)
  if (match?.logicalFileId) {
    await client.uploadNewVersion(workspaceId, match.logicalFileId, fileName, bytes, mimeType, note)
  } else {
    await client.uploadNewFile(workspaceId, fileName, bytes, mimeType)
  }
}

async function publishArtifact(
  client: DshWorkspaceClient | null,
  workspaceId: string | undefined,
  snapshotDate: string,
  fileName: string,
  bytes: Buffer,
  mimeType: string,
  note?: string,
): Promise<void> {
  await saveLocalFlowArtifact(snapshotDate, fileName, bytes)
  if (!workspaceId || config.mock || !client) return
  await upsertWorkspaceFile(client, workspaceId, fileName, bytes, mimeType, note)
}

export async function publishFlowIndex(
  statuses: Record<FlowStepKey, FlowStepStatus>,
  baseline: BaselinePackage,
  client?: DshWorkspaceClient,
): Promise<void> {
  const workspaceId = config.dshWorkspaceId
  const md = buildFlowIndexMd(baseline.snapshotDate, statuses)
  const fileName = flowArtifactFileName('00', baseline.snapshotDate)
  const c = client ?? (!config.mock && workspaceId ? new DshWorkspaceClient() : null)
  await publishArtifact(c, workspaceId, baseline.snapshotDate, fileName, Buffer.from(md, 'utf8'), MD_MIME, 'T2 流程索引')
}

export async function publishStep01(baseline: BaselinePackage, client?: DshWorkspaceClient): Promise<void> {
  const workspaceId = config.dshWorkspaceId
  const c = client ?? (!config.mock && workspaceId ? new DshWorkspaceClient() : null)
  const date = baseline.snapshotDate
  const b01 = await buildStep01DataPrepXlsxBuffer(baseline)
  await publishArtifact(c, workspaceId, date, flowArtifactFileName('01', date), b01, XLSX_MIME, 'T2 01 数据整理')
}

export async function publishSteps01And02(baseline: BaselinePackage, client?: DshWorkspaceClient): Promise<void> {
  const workspaceId = config.dshWorkspaceId
  const c = client ?? (!config.mock && workspaceId ? new DshWorkspaceClient() : null)
  const date = baseline.snapshotDate
  await publishStep01(baseline, c ?? undefined)
  const b02 = await buildStep02BuyerReplyXlsxBuffer(baseline)
  await publishArtifact(c, workspaceId, date, flowArtifactFileName('02', date), b02, XLSX_MIME, 'T2 02 欠料回复')
  await publishFlowIndex(
    {
      '01': 'done',
      '02': 'waiting_buyer',
      '03': 'pending',
      '04': 'pending',
      '05': 'pending',
      '06': 'pending',
    },
    baseline,
    c ?? undefined,
  )
}

export async function publishStep03(baseline: BaselinePackage, agentOutput: string, client?: DshWorkspaceClient): Promise<void> {
  const workspaceId = config.dshWorkspaceId
  const c = client ?? (!config.mock && workspaceId ? new DshWorkspaceClient() : null)
  const date = baseline.snapshotDate
  const bytes = await buildStep03ShortageXlsxBuffer(baseline, agentOutput)
  await publishArtifact(c, workspaceId, date, flowArtifactFileName('03', date), bytes, XLSX_MIME, 'T2 03 欠料协同')
}

export async function publishStep04(baseline: BaselinePackage, client?: DshWorkspaceClient): Promise<void> {
  const workspaceId = config.dshWorkspaceId
  const c = client ?? (!config.mock && workspaceId ? new DshWorkspaceClient() : null)
  const date = baseline.snapshotDate
  const bytes = await buildStep04KitXlsxBuffer(baseline)
  await publishArtifact(c, workspaceId, date, flowArtifactFileName('04', date), bytes, XLSX_MIME, 'T2 04 齐料判断')
}

export async function publishSteps05And06AndIndex(
  baseline: BaselinePackage,
  plan: MesProductionPlan,
  schedulingOutput: string,
  planPath: string,
  mesWrite: MesWriteResult,
  client?: DshWorkspaceClient,
): Promise<void> {
  const workspaceId = config.dshWorkspaceId
  const c = client ?? (!config.mock && workspaceId ? new DshWorkspaceClient() : null)
  const date = baseline.snapshotDate
  const b05 = await buildStep05PlanXlsxBuffer(plan, schedulingOutput)
  const b06 = await buildStep06WritebackXlsxBuffer({
    snapshotDate: date,
    planPath,
    planLineCount: plan.lines.length,
    mesWrite,
  })
  await publishArtifact(c, workspaceId, date, flowArtifactFileName('05', date), b05, XLSX_MIME, 'T2 05 排产计划')
  await publishArtifact(c, workspaceId, date, flowArtifactFileName('06', date), b06, XLSX_MIME, 'T2 06 反写回执')
  await publishFlowIndex(
    {
      '01': 'done',
      '02': 'done',
      '03': 'done',
      '04': 'done',
      '05': 'done',
      '06': 'done',
    },
    baseline,
    c ?? undefined,
  )
}
