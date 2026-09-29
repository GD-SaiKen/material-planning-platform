import ExcelJS from 'exceljs'
import { config } from '../config.js'
import type { MesShiftRow } from './mes-mapping.js'
import { aggregateShiftOutput, mapWorksite, toInt, toIsoDate } from './mes-mapping.js'
import { lightMesPost, mesApiBase, mesApiConfigured } from './lightmes-http.js'

export interface MesReadResult {
  rows: MesShiftRow[]
  source: 'api' | 'skip'
  aggregates?: Partial<Record<'SP' | 'BC' | 'LP', number>>
}

const REPORT_PATH = '/open/workorderTaskStatisticsController/selectWorkorderTaskActionStatistics'

interface TaskActionRow {
  workDate?: string
  taskStartTime?: string
  shiftName?: string
  shiftTimeName?: string
  workcenterName?: string
  workcenterNo?: string
  goodQty?: number
}

function dayRange(targetDate: string): { startTime: string; endTime: string; startDate: string; endDate: string } {
  return {
    startTime: `${targetDate} 00:00:00`,
    endTime: `${targetDate} 23:59:59`,
    startDate: targetDate,
    endDate: targetDate,
  }
}

function rowProductionDate(row: TaskActionRow): string | null {
  const d = toIsoDate(row.workDate) ?? toIsoDate(row.taskStartTime)
  return d
}

function toMesShiftRows(records: TaskActionRow[], targetDate: string): MesShiftRow[] {
  const out: MesShiftRow[] = []
  for (const row of records) {
    const productionDate = rowProductionDate(row)
    if (productionDate !== targetDate) continue
    const workCenter = String(row.workcenterName ?? row.workcenterNo ?? '').trim()
    if (!workCenter || !mapWorksite(workCenter)) continue
    const completedQty = toInt(row.goodQty)
    if (completedQty == null || completedQty <= 0) continue
    out.push({
      productionDate,
      shift: row.shiftTimeName ?? row.shiftName,
      workCenter,
      completedQty,
    })
  }
  return out
}

async function fetchTaskActionPage(targetDate: string, pageNum: number): Promise<TaskActionRow[]> {
  const range = dayRange(targetDate)
  const body: Record<string, unknown> = {
    pageNum,
    pageSize: 500,
    ...range,
    startDateStr: targetDate,
    endDateStr: targetDate,
  }
  if (config.mesTid != null) body.tid = config.mesTid

  const data = await lightMesPost<TaskActionRow[] | { data?: TaskActionRow[] }>(REPORT_PATH, body)
  if (Array.isArray(data)) return data
  if (data && typeof data === 'object' && Array.isArray((data as { data?: TaskActionRow[] }).data)) {
    return (data as { data: TaskActionRow[] }).data
  }
  return []
}

/** LightMES 报工明细 → 当班完工行（对齐 mes.py 成品线汇总）。 */
export async function fetchMesShiftOutput(targetDate: string): Promise<MesReadResult> {
  if (!mesApiConfigured()) return { rows: [], source: 'skip' }

  const all: TaskActionRow[] = []
  for (let page = 1; page <= 20; page++) {
    const chunk = await fetchTaskActionPage(targetDate, page)
    if (chunk.length === 0) break
    all.push(...chunk)
    if (chunk.length < 500) break
  }

  const rows = toMesShiftRows(all, targetDate)
  const aggregates = aggregateShiftOutput(rows, targetDate)
  return { rows, source: 'api', aggregates }
}

/** 将 API 行写成 kaohe 可识别的 MES xlsx（首行含 生产日期/工作中心/当班完工）。 */
export async function writeMesWorkbookForInbox(destPath: string, rows: MesShiftRow[]): Promise<void> {
  const wb = new ExcelJS.Workbook()
  const ws = wb.addWorksheet('投产')
  ws.addRow(['生产日期', '班次', '工作中心', '', '', '', '', '', '', '', '', '', '', '', '当班完工'])
  for (const row of rows) {
    ws.addRow([row.productionDate, row.shift ?? '', row.workCenter, '', '', '', '', '', '', '', '', '', '', '', row.completedQty])
  }
  await wb.xlsx.writeFile(destPath)
}

export function describeMesApiEndpoint(): string {
  return `${mesApiBase()}${REPORT_PATH}`
}
