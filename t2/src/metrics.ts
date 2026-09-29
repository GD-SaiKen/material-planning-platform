import type { DraftRecord } from './types.js'

/** 已决草稿中采纳+改稿占比；无已决项则为 null */
export function adoptionRate(drafts: DraftRecord[]): number | null {
  const decided = drafts.filter(d => d.status !== 'pending')
  if (decided.length === 0) return null
  const kept = decided.filter(d => d.status === 'adopted' || d.status === 'edited')
  return kept.length / decided.length
}

export const UPGRADE_RULE = '连续 3 个工作日采纳率 ≥90% 才升 L3；本周只展示，不自动升级。'
