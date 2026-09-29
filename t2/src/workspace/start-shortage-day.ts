import { config } from '../config.js'
import { loadJson, storePath } from '../stores/json-store.js'
import type { PipelineResult } from '../types.js'
import { ensureWorkspaceDemoReady } from './demo-runtime.js'
import { outreachAllMappedBuyers } from './buyer-outreach.js'
import { resolveShortRowsForOutreach } from './outreach-short-rows.js'

export interface ShortageDayOutreachItem {
  buyerName: string
  sessionId: string
  runId: string
  created: boolean
}

export interface StartShortageDayResult {
  snapshotDate: string
  demoReady: 'skipped' | 'already' | 'seeded'
  outreach: ShortageDayOutreachItem[]
}

export async function startShortageDay(input: { workspaceId?: string } = {}): Promise<StartShortageDayResult> {
  const workspaceId = input.workspaceId?.trim()
  if (workspaceId && config.dshWorkspaceId && workspaceId !== config.dshWorkspaceId) {
    throw Object.assign(
      new Error(`workspaceId 与 T2 配置的 DSH_WORKSPACE_ID 不一致`),
      { status: 409, code: 'workspace_mismatch' },
    )
  }
  if (!config.dshWorkspaceId) {
    throw new Error('DSH_WORKSPACE_ID 未配置')
  }

  const demoReady = await ensureWorkspaceDemoReady()
  const last = await loadJson<PipelineResult | null>(
    storePath(config.dataDir, 'last-pipeline.json'),
    null,
  )
  if (!last?.baseline) {
    throw new Error('基线未生成，无法发起欠料催办')
  }

  const short = await resolveShortRowsForOutreach(last.baseline)
  const outreach = await outreachAllMappedBuyers(last.baseline, short)

  return {
    snapshotDate: last.baseline.snapshotDate,
    demoReady,
    outreach,
  }
}
