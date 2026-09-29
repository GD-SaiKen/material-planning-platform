import type { BaselinePackage } from '../types.js'
import type { MesWriteResult } from '../t1/mes-write-port.js'

export function buildWritebackReceiptMarkdown(input: {
  snapshotDate: string
  baselineFingerprint: string
  planPath: string
  planLineCount: number
  mesWrite: MesWriteResult
}): string {
  return `# MES 反写回执（T1）

- 快照日: ${input.snapshotDate}
- 基线指纹: ${input.baselineFingerprint}
- 计划单: ${input.planPath}
- 计划行数: ${input.planLineCount}
- writeStatus: ${input.mesWrite.writeStatus}
- 说明: ${input.mesWrite.message}
${input.mesWrite.mesOrderIds?.length ? `- 工单: ${input.mesWrite.mesOrderIds.join(', ')}` : ''}

> 本文件由 T2 生成；排产 Agent 仅解读，不执行写回。
`
}

export function writebackReceiptFromPlan(
  baseline: BaselinePackage,
  planPath: string,
  planLineCount: number,
  mesWrite: MesWriteResult,
): string {
  return buildWritebackReceiptMarkdown({
    snapshotDate: baseline.snapshotDate,
    baselineFingerprint: baseline.fingerprint,
    planPath,
    planLineCount,
    mesWrite,
  })
}
