import type { BaselinePackage, GateColor } from '../types.js'

export interface GateScanResult {
  gate: GateColor
  reasons: string[]
}

/** 门控扫描：金额合同/跨周/11行/齐套公式等硬规则 */
export function scanGate(baseline: BaselinePackage, options?: { forceRed?: boolean }): GateScanResult {
  const reasons: string[] = []

  if (options?.forceRed) {
    reasons.push('演示：人为触发红灯冻结')
    return { gate: 'red', reasons }
  }

  if (baseline.kitSummary.total <= 0) {
    reasons.push('齐套矩阵为空')
    return { gate: 'red', reasons }
  }

  const fmtRatio = baseline.kitSummary.fmt / baseline.kitSummary.total
  if (fmtRatio > 0.35) {
    reasons.push(`待回复/格式异常占比过高 (${(fmtRatio * 100).toFixed(0)}%)`)
    return { gate: 'yellow', reasons }
  }

  if (baseline.kaoheRows?.some(r => r.target != null && r.value != null && r.value < r.target * 0.5)) {
    reasons.push('日考核存在严重未达标项')
    return { gate: 'yellow', reasons }
  }

  return { gate: 'green', reasons }
}

export function needsCrossWeekSignoff(text: string): boolean {
  return /跨周|需人工签字|签字提示/i.test(text)
}
