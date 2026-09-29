import { createHash } from 'node:crypto'
import { config } from '../config.js'
import { runPipelineAgentStages } from '../pipeline-agents.js'
import type { PipelineOptions } from '../types.js'
import type { BaselinePackage, PipelineResult } from '../types.js'
import { loadJson, storePath } from '../stores/json-store.js'
import {
  applyRepliesToShortRows,
  buyerReplyCoverage,
  buyerReplyFileNameCandidates,
  mergeRepliesIntoBaselineMarkdown,
  parseBuyerReplyXlsx,
  parseShortRowsFromBaselineMarkdown,
  sheetFingerprint,
} from './buyer-reply-sheet.js'
import { DshWorkspaceClient } from './dsh-workspace-client.js'
import { loadBuyerReplyWatch, saveBuyerReplyWatch, type BuyerReplyWatchState } from './buyer-reply-state.js'

export type WatchOutcome = 'no_state' | 'unchanged' | 'continued'

/** 有比已处理版本更新的 02，就按表内已填回复继续下游（不要求填满）。 */
export function shouldProcessBuyerReplyVersion(versionNo: number, lastProcessedVersionNo: number): boolean {
  return versionNo > lastProcessedVersionNo
}

export function buyerReplyWatchIntervalMs(): number {
  const n = Number(process.env.DSH_WATCH_INTERVAL_MS ?? '15000')
  return Number.isFinite(n) && n >= 1000 ? n : 15000
}

async function resolveBuyerReplyFile(
  client: DshWorkspaceClient,
  state: BuyerReplyWatchState,
): Promise<{ logicalFileId: string; fileName: string; versionNo: number }> {
  try {
    const versionNo = await client.getCurrentVersionNo(state.workspaceId, state.logicalFileId)
    return { logicalFileId: state.logicalFileId, fileName: state.fileName, versionNo }
  } catch {
    const names = buyerReplyFileNameCandidates(state.snapshotDate)
    for (const name of names) {
      const match = (await client.listFiles(state.workspaceId, name)).find(f => f.name === name)
      if (match?.logicalFileId) {
        const versionNo = await client.getCurrentVersionNo(state.workspaceId, match.logicalFileId)
        return { logicalFileId: match.logicalFileId, fileName: match.name, versionNo }
      }
    }
    throw new Error('团队空间未找到 02 欠料回复表（含旧文件名）')
  }
}

export async function watchBuyerRepliesAndContinue(
  options: PipelineOptions = {},
): Promise<WatchOutcome> {
  const state = await loadBuyerReplyWatch()
  if (!state) return 'no_state'

  if (config.mock) {
    return 'unchanged'
  }

  const client = new DshWorkspaceClient()
  const target = await resolveBuyerReplyFile(client, state)
  state.logicalFileId = target.logicalFileId
  state.fileName = target.fileName

  if (!shouldProcessBuyerReplyVersion(target.versionNo, state.lastProcessedVersionNo)) {
    await saveBuyerReplyWatch(state)
    return 'unchanged'
  }

  const bytes = await client.downloadVersion(state.workspaceId, target.logicalFileId, target.versionNo)
  const sheetRows = await parseBuyerReplyXlsx(bytes)
  const coverage = buyerReplyCoverage(sheetRows)
  const fp = sheetFingerprint(sheetRows)

  state.lastSeenVersionNo = target.versionNo
  state.lastSheetFingerprint = fp
  state.updatedAt = new Date().toISOString()
  await saveBuyerReplyWatch(state)

  const last = await loadJson<PipelineResult | null>(
    storePath(config.dataDir, 'last-pipeline.json'),
    null,
  )
  if (!last || last.baseline.snapshotDate !== state.snapshotDate) {
    throw new Error('last-pipeline 与 watch 快照日不一致，无法从工作台 02 继续下游')
  }

  const short = parseShortRowsFromBaselineMarkdown(last.baseline.markdown)
  const mergedShort = applyRepliesToShortRows(short, sheetRows)
  const mergedMarkdown = mergeRepliesIntoBaselineMarkdown(last.baseline.markdown, mergedShort)
  const baseline: BaselinePackage = {
    ...last.baseline,
    markdown: mergedMarkdown,
    fingerprint: createHash('sha256').update(mergedMarkdown).digest('hex').slice(0, 16),
  }

  const runAt = new Date().toISOString()
  const result: PipelineResult = {
    gate: last.gate,
    baseline,
    signoffs: [],
    redTickets: last.redTickets ?? [],
    corrections: [],
  }

  console.log(`工作台 02 v${target.versionNo} 已填 ${coverage.filled}/${coverage.total}，按已填继续`)
  await runPipelineAgentStages(baseline, result, options, runAt)

  state.lastProcessedVersionNo = target.versionNo
  state.updatedAt = new Date().toISOString()
  await saveBuyerReplyWatch(state)
  return 'continued'
}

export function startBuyerReplyWatchLoop(options: {
  intervalMs?: number
  onTick?: (outcome: WatchOutcome) => void
  onError?: (err: unknown) => void
} = {}): { stop: () => void } {
  const intervalMs = options.intervalMs ?? buyerReplyWatchIntervalMs()
  let stopped = false
  let inFlight = false

  const tick = async (): Promise<void> => {
    if (stopped || inFlight) return
    inFlight = true
    try {
      const outcome = await watchBuyerRepliesAndContinue()
      options.onTick?.(outcome)
    } catch (err) {
      options.onError?.(err)
    } finally {
      inFlight = false
    }
  }

  void tick()
  const timer = setInterval(() => {
    void tick()
  }, intervalMs)

  return {
    stop() {
      stopped = true
      clearInterval(timer)
    },
  }
}

export async function loadBaselineFromLastPipeline(): Promise<BaselinePackage | null> {
  const last = await loadJson<PipelineResult | null>(
    storePath(config.dataDir, 'last-pipeline.json'),
    null,
  )
  return last?.baseline ?? null
}
