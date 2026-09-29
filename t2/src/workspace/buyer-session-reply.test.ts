import assert from 'node:assert/strict'
import { describe, it } from 'node:test'

import { parseRepliesFromBuyerText, parseStructuredShortageReplies } from './buyer-session-reply.js'

describe('parseRepliesFromBuyerText', () => {
  it('matches lines containing material numbers', () => {
    const text = '102801 装饰片 供应商说下周到货\n102802 另一行回复'
    const rows = parseRepliesFromBuyerText(text, ['102801', '102802'])
    assert.equal(rows.length, 2)
    assert.match(rows[0].reply, /102801/)
    assert.match(rows[1].reply, /102802/)
  })

  it('uses full text when only one mat', () => {
    const rows = parseRepliesFromBuyerText('整段微信原文', ['102801'])
    assert.equal(rows.length, 1)
    assert.equal(rows[0].reply, '整段微信原文')
  })
})

describe('parseStructuredShortageReplies', () => {
  it('parses confirm and defer blocks with wo', () => {
    const text = [
      '【欠料行回复】',
      '工单号：2301-001',
      '欠料信息A：MAT-1',
      '动作：确认',
      '回复确认：2026-09-20',
      '回复内容：供应商周三到货',
      '',
      '【欠料行回复】',
      '工单号：2301-002',
      '欠料信息A：MAT-2',
      '动作：延期',
      '回复确认：延期至 2026-09-25',
    ].join('\n')
    const rows = parseStructuredShortageReplies(text)
    assert.equal(rows.length, 2)
    assert.equal(rows[0].wo, '2301-001')
    assert.equal(rows[0].reply, '供应商周三到货')
    assert.equal(rows[1].reply, '延期至 2026-09-25')
  })
})
