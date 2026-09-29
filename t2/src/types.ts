export type GateColor = 'green' | 'yellow' | 'red'

import type { KitRow, ShortRow } from './t1/extract-orders.js'

export interface BaselinePackage {
  generatedAt: string
  snapshotDate: string
  kaoheRows?: Array<{ name: string; value: number | null; target: number | null; doubt?: boolean }>
  kitSummary: { total: number; done: number; can: number; wait: number; fmt: number }
  markdown: string
  fingerprint: string
  orderWorkOrders?: string[]
  kitRows?: KitRow[]
  shortRows?: ShortRow[]
}

export interface DraftRecord {
  id: string
  stage: 'shortage' | 'scheduling'
  runId?: string
  agentId: string
  aiOutput: string
  humanOutput?: string
  status: 'pending' | 'adopted' | 'rejected' | 'edited'
  createdAt: string
}

export interface SignoffRecord {
  id: string
  type: 'cross_week' | 'amount_limit' | 'supplier_dispute'
  description: string
  signedBy?: string
  signedAt?: string
  required: boolean
}

export interface RedLightTicket {
  id: string
  reason: string
  runId?: string
  agentVersion?: string
  summary: string
  createdAt: string
  resolvedAt?: string
}

export interface CorrectionLog {
  id: string
  draftId: string
  field: string
  aiValue: string
  humanValue: string
  operator: string
  at: string
}

export interface LastFailed {
  at: string
  kind: 'run.failed' | 'gate'
  snapshotDate: string
}

export interface PipelineOptions {
  runAt?: string
  forceRed?: boolean
  simulateRunFailed?: boolean
  autoAdopt?: boolean
  autoSign?: boolean
  snapshotDate?: string
  /** 配置团队空间时仍立即跑 Agent（跳过欠料表停等） */
  bypassBuyerReplyWait?: boolean
}

export interface PipelineResult {
  gate: GateColor
  baseline: BaselinePackage
  shortageDraft?: DraftRecord
  schedulingDraft?: DraftRecord
  signoffs: SignoffRecord[]
  redTickets: RedLightTicket[]
  mesHandoffPath?: string
  mesPlanPath?: string
  mesWriteStatus?: string
  corrections: CorrectionLog[]
}
