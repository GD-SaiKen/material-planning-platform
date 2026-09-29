import { config } from '../config.js'
import { httpJson } from '../http-json.js'
import type { ShortRow } from '../t1/extract-orders.js'
import type { BaselinePackage } from '../types.js'

export interface OutreachRowPayload {
  mat: string
  name: string
  gap: string
  vendor: string
  wo: string
  due: string
  onlineDate: string
  productName: string
  heldWorkOrderCount: number
  status: '待回复' | '已延期'
}

export function shortRowsForBuyer(short: ShortRow[], buyerName: string): ShortRow[] {
  return short.filter(row => (row.buyer ?? '').trim() === buyerName.trim())
}

function heldWorkOrderCountForMat(rows: ShortRow[], mat: string): number {
  const key = mat.trim()
  if (!key) return 1
  return rows.filter(r => (r.mat ?? r.pn ?? '').trim() === key).length
}

export function toOutreachRows(rows: ShortRow[], _snapshotDate: string): OutreachRowPayload[] {
  return rows.map(row => {
    const mat = row.mat ?? row.pn ?? ''
    return {
      mat,
      name: row.name ?? '',
      gap: row.def != null ? String(row.def) : '',
      vendor: row.vendor ?? '',
      wo: row.wo ?? '',
      due: row.due ?? '',
      onlineDate: row.need ?? '',
      productName: row.productName ?? '',
      heldWorkOrderCount: heldWorkOrderCountForMat(rows, mat),
      status: '待回复',
    }
  })
}

export async function openBuyerOutreachSession(input: {
  buyerName: string
  targetUserId: string
  baseline: BaselinePackage
  rows: ShortRow[]
}): Promise<{ sessionId: string; runId: string; created: boolean }> {
  if (!config.dshWorkspaceId) throw new Error('DSH_WORKSPACE_ID 未配置')
  const key = config.t2IntegrationKey
  if (!key) throw new Error('T2_INTEGRATION_KEY 未配置，无法代开会话')
  const memberId = config.dshShortageAgentMemberId
  if (!memberId) throw new Error('DSH_SHORTAGE_AGENT_MEMBER_ID 未配置')

  const outreachRows = toOutreachRows(input.rows, input.baseline.snapshotDate)
  const dedupeKey = `shortage:${config.dshWorkspaceId}:${input.targetUserId}:${input.baseline.snapshotDate}`
  const url = `${config.dshWorkBaseUrl.replace(/\/$/, '')}/api/workbench/v1/integrations/shortage-outreach`
  // Node fetch 按规范屏蔽 4190（ManageSieve）；dsh-work 监听该端口，必须走 node:http
  const response = await httpJson<{ data?: { sessionId?: string; runId?: string; created?: boolean }; error?: { message?: string } }>(url, {
    method: 'POST',
    headers: {
      'X-T2-Integration-Key': key,
    },
    body: {
      workspaceId: config.dshWorkspaceId,
      targetUserId: input.targetUserId,
      buyerName: input.buyerName,
      snapshotDate: input.baseline.snapshotDate,
      workspaceAgentMemberId: memberId,
      dedupeKey,
      title: `欠料催办 · ${input.buyerName} · ${input.baseline.snapshotDate}`,
      rows: outreachRows,
    },
  })
  if (response.status < 200 || response.status >= 300) {
    const message = response.data.error?.message ?? JSON.stringify(response.data).slice(0, 300)
    throw new Error(`代开欠料催办会话失败 ${response.status}: ${message}`)
  }
  return {
    sessionId: response.data.data?.sessionId ?? '',
    runId: response.data.data?.runId ?? '',
    created: response.data.data?.created ?? false,
  }
}

export interface BuyerOutreachResult {
  buyerName: string
  sessionId: string
  runId: string
  created: boolean
}

export async function outreachAllMappedBuyers(
  baseline: BaselinePackage,
  short: ShortRow[],
): Promise<BuyerOutreachResult[]> {
  const map = config.buyerWorkbenchUserIds
  const results: BuyerOutreachResult[] = []
  if (map.size === 0) {
    console.log('T2 欠料催办：未配置 T2_BUYER_OUTREACH，跳过代开会话')
    return results
  }
  for (const [buyerName, userId] of map) {
    const slice = shortRowsForBuyer(short, buyerName)
    if (slice.length === 0) continue
    const result = await openBuyerOutreachSession({ buyerName, targetUserId: userId, baseline, rows: slice })
    console.log(`T2 欠料催办：${buyerName} ${result.created ? '已新建' : '已存在'} 会话 ${result.sessionId}`)
    results.push({
      buyerName,
      sessionId: result.sessionId,
      runId: result.runId,
      created: result.created,
    })
  }
  return results
}
