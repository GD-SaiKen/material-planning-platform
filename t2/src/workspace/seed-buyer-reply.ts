import { createHash } from 'node:crypto'
import type { BaselinePackage } from '../types.js'
import { config } from '../config.js'
import {
  buyerReplyFileName,
  buyerReplyFileNameCandidates,
} from './buyer-reply-sheet.js'
import { DshWorkspaceClient } from './dsh-workspace-client.js'
import { loadBuyerReplyWatch, saveBuyerReplyWatch, type BuyerReplyWatchState } from './buyer-reply-state.js'
import { publishSteps01And02 } from './flow-artifacts.js'

async function resolveBuyerReplyLogicalFile(
  client: DshWorkspaceClient,
  workspaceId: string,
  snapshotDate: string,
): Promise<{ logicalFileId: string; versionNo: number; fileName: string }> {
  const preferred = buyerReplyFileName(snapshotDate)
  const names = buyerReplyFileNameCandidates(snapshotDate)
  for (const name of names) {
    const match = (await client.listFiles(workspaceId, name)).find(f => f.name === name)
    if (match?.logicalFileId) {
      const versionNo = await client.getCurrentVersionNo(workspaceId, match.logicalFileId)
      return { logicalFileId: match.logicalFileId, versionNo, fileName: match.name }
    }
  }
  const fallback = (await client.listFiles(workspaceId, preferred)).find(f => f.name === preferred)
  if (fallback?.logicalFileId) {
    const versionNo = await client.getCurrentVersionNo(workspaceId, fallback.logicalFileId)
    return { logicalFileId: fallback.logicalFileId, versionNo, fileName: preferred }
  }
  throw new Error('团队空间未找到 02 欠料回复表，请检查上传权限')
}

export async function seedBuyerReplySheetToWorkspace(baseline: BaselinePackage): Promise<BuyerReplyWatchState> {
  const workspaceId = config.dshWorkspaceId
  if (!workspaceId) {
    throw new Error('DSH_WORKSPACE_ID 未配置，无法上传欠料回复表')
  }
  const fileName = buyerReplyFileName(baseline.snapshotDate)
  if (config.mock) {
    const state: BuyerReplyWatchState = {
      workspaceId,
      logicalFileId: 'mock-logical-file',
      fileName,
      snapshotDate: baseline.snapshotDate,
      baselineFingerprint: baseline.fingerprint,
      lastSeenVersionNo: 1,
      lastProcessedVersionNo: 1,
      lastSheetFingerprint: '',
      updatedAt: new Date().toISOString(),
    }
    await saveBuyerReplyWatch(state)
    return state
  }

  const client = new DshWorkspaceClient()
  await publishSteps01And02(baseline, client)
  const { logicalFileId, versionNo, fileName: resolvedName } = await resolveBuyerReplyLogicalFile(
    client,
    workspaceId,
    baseline.snapshotDate,
  )

  const state: BuyerReplyWatchState = {
    workspaceId,
    logicalFileId,
    fileName: resolvedName,
    snapshotDate: baseline.snapshotDate,
    baselineFingerprint: baseline.fingerprint,
    lastSeenVersionNo: versionNo,
    lastProcessedVersionNo: versionNo,
    lastSheetFingerprint: createHash('sha256').update('empty').digest('hex').slice(0, 16),
    updatedAt: new Date().toISOString(),
  }
  await saveBuyerReplyWatch(state)
  return state
}
