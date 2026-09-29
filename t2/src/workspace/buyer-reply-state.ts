import { loadJson, saveJson, storePath } from '../stores/json-store.js'
import { config } from '../config.js'

export interface BuyerReplyWatchState {
  workspaceId: string
  logicalFileId: string
  fileName: string
  snapshotDate: string
  baselineFingerprint: string
  lastSeenVersionNo: number
  lastProcessedVersionNo: number
  lastSheetFingerprint: string
  updatedAt: string
}

const FILE = 'buyer-reply-watch.json'

export async function loadBuyerReplyWatch(): Promise<BuyerReplyWatchState | null> {
  return loadJson<BuyerReplyWatchState | null>(storePath(config.dataDir, FILE), null)
}

export async function saveBuyerReplyWatch(state: BuyerReplyWatchState): Promise<void> {
  await saveJson(storePath(config.dataDir, FILE), state)
}
