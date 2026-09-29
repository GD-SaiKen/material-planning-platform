import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import type { BaselinePackage, DraftRecord, SignoffRecord } from '../types.js'

export async function writeMesHandoffStub(
  outputDir: string,
  input: {
    runAt: string
    baseline: BaselinePackage
    shortage?: DraftRecord
    scheduling?: DraftRecord
    signoffs: SignoffRecord[]
    mesPlanPath?: string
    mesWriteStatus?: string
  },
): Promise<string> {
  const dir = join(outputDir, 'mes-handoff')
  await mkdir(dir, { recursive: true })
  const fileName = `handoff-${input.runAt.replace(/[:.]/g, '-')}.json`
  const path = join(dir, fileName)
  const payload = {
    schema: 'mes-handoff-stub/v1',
    generatedAt: new Date().toISOString(),
    runAt: input.runAt,
    snapshotDate: input.baseline.snapshotDate,
    fingerprint: input.baseline.fingerprint,
    shortageRunId: input.shortage?.runId,
    schedulingRunId: input.scheduling?.runId,
    signoffs: input.signoffs.map(s => ({
      id: s.id,
      type: s.type,
      signed: Boolean(s.signedAt),
      signedBy: s.signedBy,
    })),
    mesPlanPath: input.mesPlanPath,
    mesWriteStatus: input.mesWriteStatus ?? 'pending_mes_api',
    note: '科学排产计划单已生成；MES 反写经 MesWritePort，写口未定时仅落盘',
  }
  await writeFile(path, `${JSON.stringify(payload, null, 2)}\n`, 'utf8')
  return path
}
