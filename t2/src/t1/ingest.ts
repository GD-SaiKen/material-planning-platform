import { join } from 'node:path'
import { config } from '../config.js'
import { pullQlbgToInbox } from './erp-adapter.js'
import { fetchMesShiftOutput, writeMesWorkbookForInbox } from './mes-client.js'
import { mesApiConfigured } from './lightmes-http.js'
import { copyIntoInbox, ensureInboxDir, mesDestName } from './inbox.js'
import { pollTuyinToInbox } from './tuyin-poller.js'

export interface IngestResult {
  at: string
  qlbg?: string
  tuyin?: string | null
  mes?: string
  errors: string[]
}

export class T1IngestError extends Error {
  constructor(message: string, readonly details: string[] = []) {
    super(message)
    this.name = 'T1IngestError'
  }
}

/** 生产日开始前拉齐四源（写入 kaohe inbox）。demo/mock 模式跳过。 */
export async function ingestDailySources(targetDate: string): Promise<IngestResult> {
  if (!config.isProduction) {
    return { at: new Date().toISOString(), errors: [] }
  }

  await ensureInboxDir()
  const errors: string[] = []
  const result: IngestResult = { at: new Date().toISOString(), errors }

  try {
    const erp = await pullQlbgToInbox()
    result.qlbg = erp.qlbgPath
  } catch (err) {
    errors.push(`ERP/QLBG: ${err instanceof Error ? err.message : String(err)}`)
  }

  try {
    const tuyin = await pollTuyinToInbox()
    result.tuyin = tuyin.tuyinPath
    if (!tuyin.tuyinPath && config.tuyinWatchDir) {
      errors.push('涂印: 监视目录已配置但未拉到文件')
    }
  } catch (err) {
    errors.push(`涂印: ${err instanceof Error ? err.message : String(err)}`)
  }

  try {
    const mes = await fetchMesShiftOutput(targetDate)
    if (mes.source === 'api' && mes.rows.length > 0) {
      const dest = join(await ensureInboxDir(), mesDestName())
      await writeMesWorkbookForInbox(dest, mes.rows)
      result.mes = dest
    } else if (mesApiConfigured()) {
      errors.push('MES API 已配置但未返回行数据')
    }
  } catch (err) {
    errors.push(`MES: ${err instanceof Error ? err.message : String(err)}`)
  }

  const masterPath = config.masterCapacityPath?.trim()
  if (masterPath) {
    try {
      await copyIntoInbox(masterPath, basenameOrDefault(masterPath, '中宇产能表.xlsx'))
    } catch (err) {
      errors.push(`主表: ${err instanceof Error ? err.message : String(err)}`)
    }
  }

  if (errors.length) {
    throw new T1IngestError('T1 取数未全部成功', errors)
  }
  return result
}

function basenameOrDefault(path: string, fallback: string): string {
  const parts = path.replace(/\\/g, '/').split('/')
  const base = parts[parts.length - 1]
  return base && base.toLowerCase().endsWith('.xlsx') ? base : fallback
}
