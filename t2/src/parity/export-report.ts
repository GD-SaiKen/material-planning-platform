import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { config } from '../config.js'
import { loadJson, storePath } from '../stores/json-store.js'
import type { PipelineResult } from '../types.js'

export interface ParityReport {
  exportedAt: string
  snapshotDate: string
  gate: string
  baselineFingerprint: string
  kaoheRows: PipelineResult['baseline']['kaoheRows']
  kitSummary: PipelineResult['baseline']['kitSummary']
  mesPlanPath?: string
  mesWriteStatus?: string
  planLineCount?: number
  shortageRunId?: string
  schedulingRunId?: string
  redTicketSummary?: string
  sourceMode: string
  mock: boolean
}

export async function exportParityReport(
  date = new Date().toISOString().slice(0, 10),
): Promise<string> {
  const last = await loadJson<PipelineResult | null>(
    storePath(config.dataDir, 'last-pipeline.json'),
    null,
  )
  if (!last) {
    throw new Error('无 last-pipeline.json，请先 npm run pipeline')
  }

  let planLineCount: number | undefined
  if (last.mesPlanPath) {
    try {
      const { readFile } = await import('node:fs/promises')
      const plan = JSON.parse(await readFile(last.mesPlanPath, 'utf8')) as { lines?: unknown[] }
      planLineCount = plan.lines?.length ?? 0
    } catch {
      planLineCount = undefined
    }
  }

  const report: ParityReport = {
    exportedAt: new Date().toISOString(),
    snapshotDate: last.baseline.snapshotDate,
    gate: last.gate,
    baselineFingerprint: last.baseline.fingerprint,
    kaoheRows: last.baseline.kaoheRows,
    kitSummary: last.baseline.kitSummary,
    mesPlanPath: last.mesPlanPath,
    mesWriteStatus: last.mesWriteStatus,
    planLineCount,
    shortageRunId: last.shortageDraft?.runId,
    schedulingRunId: last.schedulingDraft?.runId,
    redTicketSummary: last.redTickets?.map(t => t.summary).join('; '),
    sourceMode: config.sourceMode,
    mock: config.mock,
  }

  const dir = join(config.repoRoot, 'output', 'parity', date)
  await mkdir(dir, { recursive: true })

  const jsonPath = join(dir, 'parity-report.json')
  await writeFile(jsonPath, `${JSON.stringify(report, null, 2)}\n`, 'utf8')

  const csvLines = ['name,value,target,doubt']
  for (const r of report.kaoheRows ?? []) {
    csvLines.push(`${r.name},${r.value ?? ''},${r.target ?? ''},${r.doubt ? '1' : '0'}`)
  }
  await writeFile(join(dir, 'kaohe-11-rows.csv'), `${csvLines.join('\n')}\n`, 'utf8')

  const ks = report.kitSummary
  await writeFile(
    join(dir, 'kit-summary.txt'),
    `total=${ks.total} done=${ks.done} can=${ks.can} wait=${ks.wait} fmt=${ks.fmt}\n`,
    'utf8',
  )

  await writeFile(
    join(dir, 'README.txt'),
    `双轨对账包 ${date}\n`
    + `gate=${report.gate} fingerprint=${report.baselineFingerprint}\n`
    + `planLines=${planLineCount ?? '—'} mesWrite=${report.mesWriteStatus ?? '—'}\n`
    + `详见 t2/docs/parity-daily-runbook.md\n`,
    'utf8',
  )

  return jsonPath
}
