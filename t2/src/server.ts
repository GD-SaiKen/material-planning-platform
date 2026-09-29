import { createServer, type IncomingMessage, type ServerResponse } from 'node:http'
import { createReadStream } from 'node:fs'
import { readFile, stat } from 'node:fs/promises'
import { extname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { config } from './config.js'
import { runPipeline } from './pipeline.js'
import { KaoheClient } from './clients/kaohe-client.js'
import { DshWorkbenchClient } from './clients/dsh-workbench-client.js'
import { GateStore } from './stores/gate-store.js'
import { SignOffStore } from './stores/signoff-store.js'
import { loadJson, saveJson, storePath } from './stores/json-store.js'
import { adoptionRate, UPGRADE_RULE } from './metrics.js'
import { DEMO_KAOHE_ROWS } from './t1/baseline.js'
import type { LastFailed, PipelineResult } from './types.js'
import { startWorkspaceDemoRuntime } from './workspace/demo-runtime.js'
import { assertT2IntegrationKey, processBuyerSessionReply } from './workspace/buyer-session-reply.js'
import { startShortageDay } from './workspace/start-shortage-day.js'
import { loadShortageLedger } from './workspace/shortage-ledger.js'

const webDir = resolve(fileURLToPath(new URL('../web', import.meta.url)))
const MIME: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
}

interface ClickLog {
  count: number
  events: Array<{ at: string; action: string }>
}

async function bumpClick(action: string): Promise<number> {
  const path = storePath(config.dataDir, 'human-clicks.json')
  const log = await loadJson<ClickLog>(path, { count: 0, events: [] })
  log.count += 1
  log.events.push({ at: new Date().toISOString(), action })
  await saveJson(path, log)
  return log.count
}

async function readBody(req: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = []
  for await (const chunk of req) chunks.push(chunk as Buffer)
  if (chunks.length === 0) return {}
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8')) as Record<string, unknown>
  } catch {
    return {}
  }
}

function json(res: ServerResponse, status: number, data: unknown): void {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' })
  res.end(JSON.stringify(data))
}

async function serveStatic(res: ServerResponse, pathname: string): Promise<void> {
  const rel = pathname === '/' ? '/index.html' : pathname
  const file = join(webDir, rel.replace(/^\/+/, ''))
  if (!file.startsWith(webDir)) {
    res.writeHead(403)
    res.end('forbidden')
    return
  }
  try {
    const info = await stat(file)
    if (!info.isFile()) throw new Error('not file')
    res.writeHead(200, {
      'Content-Type': MIME[extname(file)] ?? 'application/octet-stream',
      'Cache-Control': 'no-store',
    })
    createReadStream(file).pipe(res)
  } catch {
    const index = join(webDir, 'index.html')
    const html = await readFile(index, 'utf8')
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' })
    res.end(html)
  }
}

async function statePayload() {
  const gateStore = new GateStore(config.dataDir)
  const signStore = new SignOffStore(config.dataDir)
  const kaohe = new KaoheClient(config.kaoheBaseUrl)
  const liveWorkbench = new DshWorkbenchClient(
    config.dshWorkBaseUrl,
    process.env.DSH_WORKBENCH_COOKIE,
    false,
  )
  const clicks = await loadJson<ClickLog>(storePath(config.dataDir, 'human-clicks.json'), { count: 0, events: [] })
  const last = await loadJson<PipelineResult | null>(storePath(config.dataDir, 'last-pipeline.json'), null)
  const lastFailed = await loadJson<LastFailed | null>(storePath(config.dataDir, 'last-failed.json'), null)
  const drafts = await signStore.listDrafts()
  const kaoheRows = last?.baseline?.kaoheRows?.length ? last.baseline.kaoheRows : DEMO_KAOHE_ROWS
  let mesPreview: string | null = null
  if (last?.mesHandoffPath) {
    try {
      mesPreview = await readFile(last.mesHandoffPath, 'utf8')
    } catch {
      mesPreview = null
    }
  }
  const rate = adoptionRate(drafts)
  return {
    mock: config.mock,
    sourceMode: config.sourceMode,
    production: config.isProduction,
    kaoheUrl: config.kaoheBaseUrl,
    dshWorkUrl: config.dshWorkBaseUrl,
    kaoheOk: await kaohe.health(),
    dshOk: await liveWorkbench.health(),
    gate: await gateStore.getGate(),
    drafts,
    signoffs: await signStore.listSignoffs(),
    redTickets: await gateStore.listRedTickets(),
    corrections: await signStore.listCorrections(),
    clicks: clicks.count,
    last,
    lastFailed,
    kaoheRows,
    kaoheSource: last?.baseline?.kaoheRows?.length ? 'last' : 'demo-9/1',
    kitSummary: last?.baseline?.kitSummary ?? null,
    adoptionRate: rate,
    upgradeRule: UPGRADE_RULE,
    mesPreview,
  }
}

async function handleApi(req: IncomingMessage, res: ServerResponse, url: URL): Promise<void> {
  const method = req.method ?? 'GET'
  const path = url.pathname
  const gateStore = new GateStore(config.dataDir)
  const signStore = new SignOffStore(config.dataDir)

  if (method === 'GET' && path === '/api/health') {
    json(res, 200, { ok: true, mock: config.mock })
    return
  }

  if (method === 'GET' && path === '/api/shortage/ledger') {
    const header = req.headers['x-t2-integration-key']
    const provided = Array.isArray(header) ? header[0] : header
    try {
      assertT2IntegrationKey(provided)
    } catch {
      json(res, 401, { error: 'integration_unauthorized' })
      return
    }
    try {
      const ledger = await loadShortageLedger()
      json(res, 200, ledger)
    } catch (err) {
      const status = typeof err === 'object' && err !== null && 'status' in err && typeof err.status === 'number'
        ? err.status
        : 500
      json(res, status, { error: err instanceof Error ? err.message : String(err) })
    }
    return
  }

  if (method === 'POST' && path === '/api/shortage/start-day') {
    const header = req.headers['x-t2-integration-key']
    const provided = Array.isArray(header) ? header[0] : header
    try {
      assertT2IntegrationKey(provided)
    } catch {
      json(res, 401, { error: 'integration_unauthorized' })
      return
    }
    const body = await readBody(req)
    try {
      const result = await startShortageDay({
        workspaceId: typeof body.workspaceId === 'string' ? body.workspaceId : undefined,
      })
      json(res, 200, result)
    } catch (err) {
      const status = typeof err === 'object' && err !== null && 'status' in err && typeof err.status === 'number'
        ? err.status
        : 500
      json(res, status, { error: err instanceof Error ? err.message : String(err) })
    }
    return
  }

  if (method === 'POST' && path === '/api/outreach/buyer-reply') {
    const header = req.headers['x-t2-integration-key']
    const provided = Array.isArray(header) ? header[0] : header
    try {
      assertT2IntegrationKey(provided)
    } catch {
      json(res, 401, { error: 'integration_unauthorized' })
      return
    }
    const body = await readBody(req)
    try {
      const outcome = await processBuyerSessionReply({
        userId: String(body.userId ?? ''),
        runId: String(body.runId ?? ''),
        text: String(body.text ?? ''),
      })
      json(res, 200, { outcome })
    } catch (err) {
      json(res, 500, { error: err instanceof Error ? err.message : String(err) })
    }
    return
  }

  if (method === 'GET' && path === '/api/state') {
    json(res, 200, await statePayload())
    return
  }

  if (method === 'POST' && path === '/api/pipeline') {
    const body = await readBody(req)
    await bumpClick('runPipeline')
    const unattended = config.isProduction || Boolean(body.unattended)
    const result = await runPipeline({
      forceRed: Boolean(body.forceRed),
      simulateRunFailed: Boolean(body.simulateRunFailed),
      autoAdopt: unattended ? true : false,
      autoSign: unattended ? true : false,
      snapshotDate: typeof body.snapshotDate === 'string' ? body.snapshotDate : undefined,
    })
    json(res, 200, result)
    return
  }

  if (method === 'POST' && path === '/api/pipeline/retry') {
    const failed = await loadJson<LastFailed | null>(storePath(config.dataDir, 'last-failed.json'), null)
    if (!failed) {
      json(res, 409, { error: '没有可重试的失败记录' })
      return
    }
    await bumpClick('retry')
    const result = await runPipeline({
      autoAdopt: false,
      autoSign: false,
      snapshotDate: failed.snapshotDate,
    })
    json(res, 200, result)
    return
  }

  if (method === 'POST' && path === '/api/reset') {
    await bumpClick('reset')
    await signStore.resetRound()
    await gateStore.reset()
    await saveJson(storePath(config.dataDir, 'last-pipeline.json'), null)
    await saveJson(storePath(config.dataDir, 'last-failed.json'), null)
    json(res, 200, { ok: true })
    return
  }

  if (method === 'POST' && path === '/api/drafts/adopt-all') {
    await bumpClick('adoptAll')
    json(res, 200, { drafts: await signStore.adoptAllPending() })
    return
  }

  if (method === 'POST' && path === '/api/drafts/reject-all') {
    await bumpClick('rejectAll')
    json(res, 200, { drafts: await signStore.rejectAllPending() })
    return
  }

  const adoptOne = path.match(/^\/api\/drafts\/([^/]+)\/adopt$/)
  if (method === 'POST' && adoptOne) {
    await bumpClick('adopt')
    json(res, 200, { draft: await signStore.adoptDraft(decodeURIComponent(adoptOne[1])) })
    return
  }

  const rejectOne = path.match(/^\/api\/drafts\/([^/]+)\/reject$/)
  if (method === 'POST' && rejectOne) {
    await bumpClick('reject')
    json(res, 200, { draft: await signStore.rejectDraft(decodeURIComponent(rejectOne[1])) })
    return
  }

  const editOne = path.match(/^\/api\/drafts\/([^/]+)\/edit$/)
  if (method === 'POST' && editOne) {
    const body = await readBody(req)
    await bumpClick('edit')
    json(res, 200, await signStore.editDraft(decodeURIComponent(editOne[1]), String(body.humanOutput ?? '')))
    return
  }

  const signOne = path.match(/^\/api\/signoffs\/([^/]+)\/sign$/)
  if (method === 'POST' && signOne) {
    await bumpClick('sign')
    json(res, 200, { signoff: await signStore.sign(decodeURIComponent(signOne[1]), 'mc-demo') })
    return
  }

  const resolveRed = path.match(/^\/api\/red\/([^/]+)\/resolve$/)
  if (method === 'POST' && resolveRed) {
    await bumpClick('resolveRed')
    await gateStore.resolveRedTicket(decodeURIComponent(resolveRed[1]))
    json(res, 200, { redTickets: await gateStore.listRedTickets() })
    return
  }

  json(res, 404, { error: 'not found' })
}

async function maybeEnableMock(): Promise<void> {
  if (process.env.T2_MOCK === '0' || process.env.T2_MOCK === '1') return
  const workbench = new DshWorkbenchClient(
    config.dshWorkBaseUrl,
    process.env.DSH_WORKBENCH_COOKIE,
    false,
    config.dshWorkbenchOrigin,
  )
  const ok = await workbench.health()
  process.env.T2_MOCK = ok ? '0' : '1'
}

await maybeEnableMock()

const server = createServer((req, res) => {
  const url = new URL(req.url ?? '/', `http://127.0.0.1:${config.t2Port}`)
  const task = url.pathname.startsWith('/api/')
    ? handleApi(req, res, url)
    : serveStatic(res, url.pathname)
  task.catch(err => {
    json(res, 500, { error: err instanceof Error ? err.message : String(err) })
  })
})

server.listen(config.t2Port, config.t2ListenHost, () => {
  console.log(`T2 确认台 http://${config.t2ListenHost}:${config.t2Port}  mock=${config.mock} standby=${config.t2Standby}`)
  startWorkspaceDemoRuntime(msg => console.log(msg))
})
