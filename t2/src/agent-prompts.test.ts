import assert from 'node:assert/strict'
import { test } from 'node:test'
import { narrowBaselineMarkdown } from './agent-prompts.js'

test('narrowBaselineMarkdown keeps summary and caps shortage rows', () => {
  const full = `# 基线包 2026-09-01

## 齐套摘要
- 总工单: 15

## 欠料台账（全量 30 行）
- row1
- row2
- row3
- row4
- row5
- row6

## 齐套矩阵（全量 15 行）
- wo1
- wo2
- wo3
- wo4
`
  const narrow = narrowBaselineMarkdown(full, { maxShortRows: 2, maxKitRows: 1 })
  assert.match(narrow, /总工单: 15/)
  assert.match(narrow, /row1/)
  assert.match(narrow, /row2/)
  assert.doesNotMatch(narrow, /^- row6/m)
  assert.match(narrow, /wo1/)
  assert.doesNotMatch(narrow, /^- wo3/m)
})
