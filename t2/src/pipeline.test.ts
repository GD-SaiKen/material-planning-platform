import assert from 'node:assert/strict'
import { test } from 'node:test'
import { mkdtemp, rm } from 'node:fs/promises'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { runPipeline } from './pipeline.js'

test('runPipeline mock e2e', async () => {
  const dataDir = await mkdtemp(join(tmpdir(), 't2-test-'))
  process.env.T2_DATA_DIR = dataDir
  process.env.T2_MOCK = '1'

  const result = await runPipeline({ autoAdopt: true, autoSign: true })
  assert.equal(result.gate, 'green')
  assert.ok(result.shortageDraft)
  assert.ok(result.schedulingDraft)
  assert.ok(result.mesHandoffPath)
  assert.equal(result.shortageDraft?.status, 'adopted')
  assert.equal(result.schedulingDraft?.status, 'adopted')

  await rm(dataDir, { recursive: true, force: true })
})

test('runPipeline force red freezes downstream', async () => {
  const dataDir = await mkdtemp(join(tmpdir(), 't2-test-'))
  process.env.T2_DATA_DIR = dataDir
  process.env.T2_MOCK = '1'

  const result = await runPipeline({ forceRed: true })
  assert.equal(result.gate, 'red')
  assert.equal(result.shortageDraft, undefined)
  assert.ok(result.redTickets.length > 0)

  await rm(dataDir, { recursive: true, force: true })
})

test('runPipeline simulate run failed', async () => {
  const dataDir = await mkdtemp(join(tmpdir(), 't2-test-'))
  process.env.T2_DATA_DIR = dataDir
  process.env.T2_MOCK = '1'

  const result = await runPipeline({ simulateRunFailed: true })
  assert.equal(result.gate, 'red')
  assert.match(result.redTickets[0]?.reason ?? '', /run\.failed/)

  await rm(dataDir, { recursive: true, force: true })
})
