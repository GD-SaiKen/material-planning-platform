import { config } from '../config.js'
import { copyIntoInbox, latestMatchingFile, tuyinDestName } from './inbox.js'

export interface TuyinPollResult {
  tuyinPath: string | null
  watchDir: string
}

/** 从共享盘/邮箱落盘目录取最新「齐套涂印V2」并同步到 inbox。 */
export async function pollTuyinToInbox(): Promise<TuyinPollResult> {
  const watchDir = config.tuyinWatchDir?.trim()
  if (!watchDir) {
    return { tuyinPath: null, watchDir: '' }
  }
  const latest = await latestMatchingFile(watchDir, /^齐套涂印V2.*\.xlsx$/i)
  if (!latest) {
    throw new Error(`涂印监视目录无齐套涂印V2 文件: ${watchDir}`)
  }
  const dest = await copyIntoInbox(latest, tuyinDestName(latest))
  return { tuyinPath: dest, watchDir }
}
