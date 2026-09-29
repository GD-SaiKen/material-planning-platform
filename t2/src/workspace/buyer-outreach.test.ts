import assert from 'node:assert/strict'
import http from 'node:http'
import { after, before, describe, it } from 'node:test'

import { openBuyerOutreachSession } from './buyer-outreach.js'

const blockedPort = 4045

describe('openBuyerOutreachSession', () => {
  const original = {
    workspace: process.env.DSH_WORKSPACE_ID,
    key: process.env.T2_INTEGRATION_KEY,
    member: process.env.DSH_SHORTAGE_AGENT_MEMBER_ID,
    base: process.env.DSH_WORK_BASE_URL,
  }

  let seenKey = ''
  const server = http.createServer((req, res) => {
    if (req.method === 'POST' && req.url === '/api/workbench/v1/integrations/shortage-outreach') {
      seenKey = String(req.headers['x-t2-integration-key'] ?? '')
      res.writeHead(201, { 'Content-Type': 'application/json' })
      res.end(JSON.stringify({ data: { sessionId: 'session-test', runId: 'run-test', created: true } }))
      return
    }
    res.writeHead(404)
    res.end()
  })

  before(async () => {
    process.env.DSH_WORKSPACE_ID = 'ws-test'
    process.env.T2_INTEGRATION_KEY = 'test-key'
    process.env.DSH_SHORTAGE_AGENT_MEMBER_ID = 'wam-test'
    process.env.DSH_WORK_BASE_URL = `http://127.0.0.1:${blockedPort}`
    await new Promise<void>((resolve, reject) => {
      server.listen(blockedPort, '127.0.0.1', () => resolve())
      server.on('error', reject)
    })
  })

  after(async () => {
    await new Promise<void>((resolve, reject) => server.close(err => (err ? reject(err) : resolve())))
    restore('DSH_WORKSPACE_ID', original.workspace)
    restore('T2_INTEGRATION_KEY', original.key)
    restore('DSH_SHORTAGE_AGENT_MEMBER_ID', original.member)
    restore('DSH_WORK_BASE_URL', original.base)
  })

  it('posts outreach on a fetch-blocked port via node http', async () => {
    const result = await openBuyerOutreachSession({
      buyerName: '刘小靖',
      targetUserId: 'user-test',
      baseline: {
        generatedAt: '2026-09-17T00:00:00.000Z',
        snapshotDate: '2026-09-17',
        kitSummary: { total: 0, done: 0, can: 0, wait: 0, fmt: 0 },
        markdown: '',
        fingerprint: 'test',
      },
      rows: [{ mat: '101218-003G59G81', name: '左右装饰片', buyer: '刘小靖', def: 20, vendor: '明技', wo: '2026-09-17' }],
    })
    assert.equal(seenKey, 'test-key')
    assert.deepEqual(result, { sessionId: 'session-test', runId: 'run-test', created: true })
  })
})

function restore(name: string, value: string | undefined) {
  if (value === undefined) delete process.env[name]
  else process.env[name] = value
}
