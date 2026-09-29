import ExcelJS from 'exceljs'
import { toIsoDate } from './mes-mapping.js'

export interface KitZone {
  b: string
  m: string
  r?: string
}

export interface KitRow {
  wo: string
  need: string
  st?: string
  qty?: number
  z: KitZone[]
}

export interface ShortRow {
  mat?: string
  pn?: string
  name?: string
  buyer?: string
  reply?: string
  vendor?: string
  def?: number
  wo?: string
  /** 订单明细 col7 上线日期 */
  need?: string
  /** 订单明细 col6 客户交期 */
  due?: string
  /** 订单明细 col9 客户品名 */
  productName?: string
}

const BUYER_TRIPLETS: Array<{ buyer: string; aCol: number; bCol: number; replyCol: number }> = [
  { buyer: '罗萍', aCol: 13, bCol: 14, replyCol: 15 },
  { buyer: '刘七妹', aCol: 16, bCol: 17, replyCol: 18 },
  { buyer: '刘七妹(精机M68)', aCol: 19, bCol: 20, replyCol: 21 },
  { buyer: '朱金花', aCol: 22, bCol: 23, replyCol: 24 },
  { buyer: '吕昭阳', aCol: 25, bCol: 26, replyCol: 27 },
  { buyer: '刘传秀', aCol: 28, bCol: 29, replyCol: 30 },
  { buyer: '梅伟兵', aCol: 31, bCol: 32, replyCol: 33 },
  { buyer: '李贤丽', aCol: 34, bCol: 35, replyCol: 36 },
  { buyer: '屈志华', aCol: 37, bCol: 38, replyCol: 39 },
  { buyer: '于少霞', aCol: 40, bCol: 41, replyCol: 42 },
  { buyer: '李燕芳', aCol: 43, bCol: 44, replyCol: 45 },
]

const EXTERNAL_A_COLS = [22, 25, 28, 31, 34, 37, 40, 43]
const EXTERNAL_B_COLS = [23, 26, 29, 32, 35, 38, 41, 44]

function cellStr(v: ExcelJS.CellValue): string {
  if (v == null) return ''
  if (typeof v === 'object' && 'text' in v && typeof (v as { text: string }).text === 'string') {
    return (v as { text: string }).text.trim()
  }
  return String(v).trim()
}

function isBlank(v: ExcelJS.CellValue): boolean {
  return cellStr(v) === ''
}

function zoneStatus(a: ExcelJS.CellValue, b: ExcelJS.CellValue, reply: ExcelJS.CellValue): KitZone['m'] {
  if (isBlank(a) && isBlank(b)) return 'OK'
  const replyStr = cellStr(reply)
  if (/^\d{4}-\d{2}-\d{2}$/.test(replyStr) || replyStr.toUpperCase() === 'OK') return 'DATE'
  const combined = `${cellStr(a)} ${cellStr(b)}`.trim()
  if (/\d{4}-\d{2}-\d{2}/.test(combined)) return 'DATE'
  if (combined) return 'TEXT'
  return 'WAIT'
}

function replyForZone(a: ExcelJS.CellValue, b: ExcelJS.CellValue, reply: ExcelJS.CellValue): string | undefined {
  const replyStr = cellStr(reply)
  if (replyStr) return replyStr
  const combined = `${cellStr(a)} ${cellStr(b)}`.trim()
  const m = combined.match(/\d{4}-\d{2}-\d{2}/)
  return m?.[0]
}

async function loadOrderMap(masterPath: string): Promise<Map<string, ExcelJS.Row>> {
  const wb = new ExcelJS.Workbook()
  await wb.xlsx.readFile(masterPath)
  const ws = wb.getWorksheet('订单明细')
  if (!ws) throw new Error(`${masterPath} 缺少「订单明细」`)
  const map = new Map<string, ExcelJS.Row>()
  ws.eachRow((row, rowNumber) => {
    if (rowNumber < 3) return
    const wo = cellStr(row.getCell(5).value)
    if (!wo) return
    map.set(wo, row)
  })
  return map
}

async function loadQlbgOverlay(qlbgPath: string): Promise<Map<string, Record<number, ExcelJS.CellValue>>> {
  const wb = new ExcelJS.Workbook()
  await wb.xlsx.readFile(qlbgPath)
  const ws = wb.getWorksheet('sheet2')
  if (!ws) return new Map()
  const overlay = new Map<string, Record<number, ExcelJS.CellValue>>()
  ws.eachRow((row, rowNumber) => {
    if (rowNumber < 4) return
    const wo = cellStr(row.getCell(5).value)
    if (!wo) return
    const cols: Record<number, ExcelJS.CellValue> = {}
    for (const t of BUYER_TRIPLETS) {
      cols[t.aCol] = row.getCell(t.aCol).value
      cols[t.bCol] = row.getCell(t.bCol).value
      cols[t.replyCol] = row.getCell(t.replyCol).value
    }
    overlay.set(wo, cols)
  })
  return overlay
}

function getCell(row: ExcelJS.Row, col: number, overlay?: Record<number, ExcelJS.CellValue>): ExcelJS.CellValue {
  if (overlay && col in overlay) return overlay[col]
  return row.getCell(col).value
}

function externalAllBlank(row: ExcelJS.Row, overlay?: Record<number, ExcelJS.CellValue>): boolean {
  for (const c of EXTERNAL_A_COLS) if (!isBlank(getCell(row, c, overlay))) return false
  for (const c of EXTERNAL_B_COLS) if (!isBlank(getCell(row, c, overlay))) return false
  return true
}

function buildZones(row: ExcelJS.Row, overlay?: Record<number, ExcelJS.CellValue>): KitZone[] {
  const zones: KitZone[] = []
  const paintA = getCell(row, 13, overlay)
  const paintB = getCell(row, 14, overlay)
  const printA = getCell(row, 40, overlay)
  const printB = getCell(row, 41, overlay)
  const asmA = getCell(row, 14, overlay)
  const asmReply = getCell(row, 15, overlay)

  const extOk = externalAllBlank(row, overlay)
  zones.push({ b: '外购', m: extOk ? 'OK' : 'WAIT' })

  const paintSt = zoneStatus(paintA, paintB, getCell(row, 15, overlay))
  zones.push({ b: '涂装', m: paintSt === 'OK' ? 'OK' : paintSt === 'DATE' ? 'OK' : paintSt, r: replyForZone(paintA, paintB, getCell(row, 15, overlay)) })

  const printSt = zoneStatus(printA, printB, getCell(row, 42, overlay))
  zones.push({ b: '印刷', m: printSt === 'OK' ? 'OK' : printSt === 'DATE' ? 'OK' : printSt, r: replyForZone(printA, printB, getCell(row, 42, overlay)) })

  const asmSt = zoneStatus(asmA, asmA, asmReply)
  zones.push({ b: '组装', m: asmSt === 'OK' ? 'OK' : asmSt === 'DATE' ? 'OK' : asmSt, r: replyForZone(asmA, asmA, asmReply) })

  return zones
}

export async function extractKitAndShort(
  masterPath: string,
  qlbgPath?: string | null,
): Promise<{ kit: KitRow[]; short: ShortRow[] }> {
  const orders = await loadOrderMap(masterPath)
  const overlayMap = qlbgPath ? await loadQlbgOverlay(qlbgPath) : new Map()

  const kit: KitRow[] = []
  const short: ShortRow[] = []

  for (const [wo, row] of orders) {
    const overlay = overlayMap.get(wo)
    const orderNeed = (toIsoDate(row.getCell(7).value) ?? cellStr(row.getCell(7).value)) || '—'
    const orderDue = (toIsoDate(row.getCell(6).value) ?? cellStr(row.getCell(6).value)) || undefined
    const orderProductName = cellStr(row.getCell(9).value) || undefined
    const need = orderNeed
    const qtyVal = row.getCell(12).value
    const qty = typeof qtyVal === 'number' ? qtyVal : Number(cellStr(qtyVal)) || undefined
    const z = buildZones(row, overlay)
    const allOk = z.every(zone => zone.m === 'OK')
    kit.push({
      wo,
      need,
      qty,
      st: allOk ? '齐套' : z.some(zone => zone.r) ? '可排' : '待料',
      z,
    })

    for (const t of BUYER_TRIPLETS) {
      const a = getCell(row, t.aCol, overlay)
      const b = getCell(row, t.bCol, overlay)
      const reply = getCell(row, t.replyCol, overlay)
      if (isBlank(a) && isBlank(b)) continue
      const mat = cellStr(a) || cellStr(b)
      short.push({
        wo,
        mat,
        pn: mat,
        name: cellStr(b) !== mat ? cellStr(b) : undefined,
        buyer: t.buyer,
        reply: cellStr(reply) || undefined,
        need: orderNeed !== '—' ? orderNeed : undefined,
        due: orderDue,
        productName: orderProductName,
      })
    }
  }

  return { kit, short }
}
