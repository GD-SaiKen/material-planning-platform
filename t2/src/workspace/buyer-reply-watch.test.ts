import assert from 'node:assert/strict'
import { test } from 'node:test'
import { mkdtemp, rm } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { loadBuyerReplyWatch, saveBuyerReplyWatch } from './buyer-reply-state.js'
import { shouldProcessBuyerReplyVersion } from './buyer-reply-watch.js'

test('watch state roundtrip', async () => {
  const dataDir = await mkdtemp(join(tmpdir(), 't2-watch-state-'))
  const prevData = process.env.T2_DATA_DIR
  process.env.T2_DATA_DIR = dataDir
  try {
    await saveBuyerReplyWatch({
      workspaceId: 'ws-test',
      logicalFileId: 'wfile-1',
      fileName: '欠料回复-2026-09-01.xlsx',
      snapshotDate: '2026-09-01',
      baselineFingerprint: 'abc',
      lastSeenVersionNo: 1,
      lastProcessedVersionNo: 0,
      lastSheetFingerprint: '',
      updatedAt: new Date().toISOString(),
    })
    const loaded = await loadBuyerReplyWatch()
    assert.equal(loaded?.lastProcessedVersionNo, 0)
    assert.equal(loaded?.fileName, '欠料回复-2026-09-01.xlsx')
  } finally {
    if (prevData === undefined) delete process.env.T2_DATA_DIR
    else process.env.T2_DATA_DIR = prevData
    await rm(dataDir, { recursive: true, force: true })
  }
})

test('new 02 version proceeds even when replies are partial', () => {
  assert.equal(shouldProcessBuyerReplyVersion(3, 0), true)
  assert.equal(shouldProcessBuyerReplyVersion(3, 2), true)
  assert.equal(shouldProcessBuyerReplyVersion(3, 3), false)
  assert.equal(shouldProcessBuyerReplyVersion(1, 1), false)
})
