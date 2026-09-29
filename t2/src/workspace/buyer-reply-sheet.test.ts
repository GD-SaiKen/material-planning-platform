import assert from 'node:assert/strict'
import { test } from 'node:test'
import { formatShortRow } from '../t1/baseline-markdown.js'
import {
  buildBuyerReplyXlsxBuffer,
  buyerReplyCoverage,
  buyerReplyFileName,
  parseBuyerReplyXlsx,
  parseShortRowsFromBaselineMarkdown,
  shortRowsToBuyerSheetRows,
} from './buyer-reply-sheet.js'

test('buyerReplyFileName uses 02 prefix for sorting', () => {
  assert.equal(buyerReplyFileName('2026-09-01'), '02-欠料回复-2026-09-01.xlsx')
})

test('buyerReplyCoverage reports partial vs complete', () => {
  const rows = shortRowsToBuyerSheetRows([
    { mat: 'M1', reply: '' },
    { mat: 'M2', reply: '2026-09-20' },
  ])
  assert.equal(buyerReplyCoverage(rows).complete, false)
  rows[0].reply = '周三到'
  assert.equal(buyerReplyCoverage(rows).complete, true)
})

test('baseline short row roundtrips wo, gap, online, due, productName', () => {
  const row = {
    mat: '102801-001G59',
    name: '右侧装饰片',
    wo: '2301-202607290006-1-1',
    buyer: '刘小靖',
    vendor: '明技',
    def: 86,
    need: '2026-09-18',
    due: '2026-09-20',
    productName: '演示套装',
    reply: '',
  }
  const md = `## 欠料台账（全量 1 行）\n${formatShortRow(row)}`
  const parsed = parseShortRowsFromBaselineMarkdown(md)
  assert.equal(parsed[0].wo, row.wo)
  assert.equal(parsed[0].def, 86)
  assert.equal(parsed[0].need, '2026-09-18')
  assert.equal(parsed[0].due, '2026-09-20')
  assert.equal(parsed[0].productName, '演示套装')
})

test('xlsx roundtrip preserves reply column', async () => {
  const rows = shortRowsToBuyerSheetRows([
    { mat: 'PN-001', name: '垫片', buyer: '李燕芳', reply: '9/18到货' },
  ])
  const buf = await buildBuyerReplyXlsxBuffer(rows)
  const parsed = await parseBuyerReplyXlsx(buf)
  assert.equal(parsed[0].mat, 'PN-001')
  assert.equal(parsed[0].reply, '9/18到货')
})
