import assert from 'node:assert/strict'
import { test } from 'node:test'
import { mkdtemp, rm } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { saveBuyerReplyWatch } from './buyer-reply-state.js'
import { startBuyerReplyWatchLoop } from './buyer-reply-watch.js'
import { ensureWorkspaceDemoReady } from './demo-runtime.js'
import { buyerReplyFileNameCandidates } from './buyer-reply-sheet.js'

test('buyerReplyFileNameCandidates include 02 prefix and legacy name', () => {
  const names = buyerReplyFileNameCandidates('2026-09-01')
  assert.deepEqual(names, ['02-欠料回复-2026-09-01.xlsx', '欠料回复-2026-09-01.xlsx'])
})

test('ensureWorkspaceDemoReady skips mock', async () => {
  const prevMock = process.env.T2_MOCK
  const prevWs = process.env.DSH_WORKSPACE_ID
  process.env.T2_MOCK = '1'
  process.env.DSH_WORKSPACE_ID = 'ws-test'
  try {
    assert.equal(await ensureWorkspaceDemoReady(), 'skipped')
  } finally {
    if (prevMock === undefined) delete process.env.T2_MOCK
    else process.env.T2_MOCK = prevMock
    if (prevWs === undefined) delete process.env.DSH_WORKSPACE_ID
    else process.env.DSH_WORKSPACE_ID = prevWs
  }
})

test('ensureWorkspaceDemoReady already when watch state exists', async () => {
  const dataDir = await mkdtemp(join(tmpdir(), 't2-demo-ready-'))
  const prevData = process.env.T2_DATA_DIR
  const prevMock = process.env.T2_MOCK
  const prevWs = process.env.DSH_WORKSPACE_ID
  process.env.T2_DATA_DIR = dataDir
  process.env.T2_MOCK = '0'
  process.env.DSH_WORKSPACE_ID = 'ws-test'
  try {
    await saveBuyerReplyWatch({
      workspaceId: 'ws-test',
      logicalFileId: 'lf-keep',
      fileName: '02-欠料回复-2026-09-01.xlsx',
      snapshotDate: '2026-09-01',
      baselineFingerprint: 'abc',
      lastSeenVersionNo: 1,
      lastProcessedVersionNo: 0,
      lastSheetFingerprint: '',
      updatedAt: new Date().toISOString(),
    })
    assert.equal(await ensureWorkspaceDemoReady(), 'already')
  } finally {
    if (prevData === undefined) delete process.env.T2_DATA_DIR
    else process.env.T2_DATA_DIR = prevData
    if (prevMock === undefined) delete process.env.T2_MOCK
    else process.env.T2_MOCK = prevMock
    if (prevWs === undefined) delete process.env.DSH_WORKSPACE_ID
    else process.env.DSH_WORKSPACE_ID = prevWs
    await rm(dataDir, { recursive: true, force: true })
  }
})

test('buyer reply watch loop can stop', async () => {
  const prevMock = process.env.T2_MOCK
  process.env.T2_MOCK = '1'
  let ticks = 0
  const handle = startBuyerReplyWatchLoop({
    intervalMs: 40,
    onTick() {
      ticks += 1
    },
  })
  await new Promise(resolve => setTimeout(resolve, 70))
  handle.stop()
  const frozen = ticks
  await new Promise(resolve => setTimeout(resolve, 80))
  assert.ok(frozen >= 1)
  assert.equal(ticks, frozen)
  if (prevMock === undefined) delete process.env.T2_MOCK
  else process.env.T2_MOCK = prevMock
})
