import { config } from './config.js'
import { KaoheClient } from './clients/kaohe-client.js'
import { scanGate } from './gate/scan.js'
import { runPipelineAgentStages } from './pipeline-agents.js'
import { ingestDailySources, T1IngestError } from './t1/ingest.js'
import { KaoheSourceError } from './clients/kaohe-client.js'
import { GateStore } from './stores/gate-store.js'
import { saveJson, storePath } from './stores/json-store.js'
import { seedBuyerReplySheetToWorkspace } from './workspace/seed-buyer-reply.js'
import type { LastFailed, PipelineOptions, PipelineResult } from './types.js'

export type { PipelineOptions } from './types.js'

async function persist(result: PipelineResult, failed: LastFailed | null = null): Promise<PipelineResult> {
  await saveJson(storePath(config.dataDir, 'last-pipeline.json'), result)
  await saveJson(storePath(config.dataDir, 'last-failed.json'), failed)
  return result
}

export async function runPipeline(options: PipelineOptions = {}): Promise<PipelineResult> {
  const runAt = options.runAt ?? new Date().toISOString()
  const gateStore = new GateStore(config.dataDir)
  const kaohe = new KaoheClient(config.kaoheBaseUrl)

  const snapshotFallback = options.snapshotDate ?? new Date().toISOString().slice(0, 10)

  if (config.isProduction) {
    try {
      await ingestDailySources(snapshotFallback)
    } catch (err) {
      const reasons = err instanceof T1IngestError ? err.details : [err instanceof Error ? err.message : String(err)]
      const ticket = {
        id: `red-t1-${Date.now()}`,
        reason: 't1.ingest.failed',
        summary: reasons.join('; ') || 'T1 取数失败',
        createdAt: new Date().toISOString(),
      }
      await gateStore.openRedTicket(ticket)
      const redTickets = await gateStore.listRedTickets()
      return persist({
        gate: 'red',
        baseline: {
          generatedAt: new Date().toISOString(),
          snapshotDate: snapshotFallback,
          kitSummary: { total: 0, done: 0, can: 0, wait: 0, fmt: 0 },
          markdown: '# 基线未生成\n\nT1 取数失败，生产模式禁止回落 demo。',
          fingerprint: 't1-failed',
        },
        signoffs: [],
        redTickets,
        corrections: [],
      }, {
        at: new Date().toISOString(),
        kind: 'gate',
        snapshotDate: snapshotFallback,
      })
    }
  }

  let baseline
  try {
    baseline = await kaohe.buildBaseline(snapshotFallback)
  } catch (err) {
    if (err instanceof KaoheSourceError) {
      const ticket = {
        id: `red-src-${Date.now()}`,
        reason: 'sources.missing',
        summary: err.message,
        createdAt: new Date().toISOString(),
      }
      await gateStore.openRedTicket(ticket)
      const redTickets = await gateStore.listRedTickets()
      return persist({
        gate: 'red',
        baseline: {
          generatedAt: new Date().toISOString(),
          snapshotDate: snapshotFallback,
          kitSummary: { total: 0, done: 0, can: 0, wait: 0, fmt: 0 },
          markdown: `# 基线未生成\n\n${err.message}`,
          fingerprint: 'sources-missing',
        },
        signoffs: [],
        redTickets,
        corrections: [],
      }, {
        at: new Date().toISOString(),
        kind: 'gate',
        snapshotDate: snapshotFallback,
      })
    }
    throw err
  }
  const scan = scanGate(baseline, { forceRed: options.forceRed })
  await gateStore.setGate(scan.gate, scan.reasons.join('; '))

  const result: PipelineResult = {
    gate: scan.gate,
    baseline,
    signoffs: [],
    redTickets: [],
    corrections: [],
  }

  if (scan.gate === 'red') {
    const ticket = {
      id: `red-${Date.now()}`,
      reason: scan.reasons.join('; ') || '门控红灯',
      summary: `基线 ${baseline.snapshotDate} 指纹 ${baseline.fingerprint}`,
      createdAt: new Date().toISOString(),
    }
    await gateStore.openRedTicket(ticket)
    result.redTickets = await gateStore.listRedTickets()
    return persist(result, {
      at: new Date().toISOString(),
      kind: 'gate',
      snapshotDate: baseline.snapshotDate,
    })
  }

  if (config.dshWorkspaceId && !config.mock && !options.bypassBuyerReplyWait) {
    await seedBuyerReplySheetToWorkspace(baseline)
    return persist(result, null)
  }

  return runPipelineAgentStages(baseline, result, options, runAt)
}
