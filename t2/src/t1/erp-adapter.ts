import { copyFile, mkdir, writeFile } from 'node:fs/promises'
import { basename, join } from 'node:path'
import { config } from '../config.js'
import { copyIntoInbox, qlbgDestName } from './inbox.js'

export interface ErpPullResult {
  qlbgPath: string
  source: 'report' | 'file' | 'sql'
}

async function pullFromReportUrl(): Promise<Buffer> {
  const url = config.erpReportUrl?.trim()
  if (!url) throw new Error('ERP_REPORT_URL 未配置')
  const headers: Record<string, string> = {}
  const user = config.erpReportUser
  const pass = config.erpReportPassword
  if (user && pass) {
    const token = Buffer.from(`${user}:${pass}`).toString('base64')
    headers.Authorization = `Basic ${token}`
  }
  const res = await fetch(url, {
    headers,
    signal: AbortSignal.timeout(config.t1FetchTimeoutMs),
  })
  if (!res.ok) throw new Error(`ERP 报表站 ${res.status}`)
  const buf = Buffer.from(await res.arrayBuffer())
  if (buf.length < 512) throw new Error('ERP 报表响应过小，非有效 QLBG 文件')
  return buf
}

async function pullFromSqlStub(): Promise<Buffer> {
  const dsn = config.erpSqlDsn?.trim()
  if (!dsn) throw new Error('ERP_SQL_DSN 未配置')
  throw new Error('ERP 只读 SQL 适配器待 IT 提供驱动与查询；请先用 ERP_REPORT_URL 或 ERP_QLBG_PATH')
}

/** 自动拉 QLBG 并写入 kaohe inbox（禁止人工上传）。 */
export async function pullQlbgToInbox(): Promise<ErpPullResult> {
  const fixed = config.erpQlbgPath?.trim()
  if (fixed) {
    const dest = await copyIntoInbox(fixed, qlbgDestName(fixed))
    return { qlbgPath: dest, source: 'file' }
  }

  if (config.erpSqlDsn?.trim()) {
    const buf = await pullFromSqlStub()
    const name = `QLBG按人员RENA-auto-${new Date().toISOString().slice(0, 10)}.xlsx`
    const dest = await copyIntoInbox(join(config.kaoheInboxDir, name), name)
    await writeFile(dest, buf)
    return { qlbgPath: dest, source: 'sql' }
  }

  const buf = await pullFromReportUrl()
  const staging = join(config.t1StagingDir, `qlbg-${Date.now()}.xlsx`)
  await mkdir(config.t1StagingDir, { recursive: true })
  await writeFile(staging, buf)
  const dest = await copyIntoInbox(staging, qlbgDestName(staging))
  return { qlbgPath: dest, source: 'report' }
}
