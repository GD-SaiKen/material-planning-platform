import { loadJson, storePath } from '../src/stores/json-store.js'
import { config } from '../src/config.js'
import type { PipelineResult } from '../src/types.js'
import {
  consecutivePassDays,
  loadSoakLog,
  recordSoakDay,
  soakSatisfied,
} from '../src/parity/production-soak.js'

const args = process.argv.slice(2)
const pass = args.includes('--pass')
const failIdx = args.indexOf('--fail')
const note = failIdx >= 0 ? args.slice(failIdx + 1).join(' ') : undefined
const dateArg = args.find(a => /^\d{4}-\d{2}-\d{2}$/.test(a))
const date = dateArg ?? new Date().toISOString().slice(0, 10)

if (!pass && failIdx < 0) {
  console.error('用法: record-soak-day -- --pass | --fail "原因" [YYYY-MM-DD]')
  process.exit(1)
}

let meta: { gate?: string; snapshotDate?: string } | undefined
try {
  const last = await loadJson<PipelineResult | null>(
    storePath(config.dataDir, 'last-pipeline.json'),
    null,
  )
  if (last) {
    meta = { gate: last.gate, snapshotDate: last.baseline.snapshotDate }
  }
} catch {
  /* optional */
}

const log = await recordSoakDay(date, pass, note, meta)
const streak = consecutivePassDays(log.records)
console.log(
  `soak ${date}: ${pass ? 'PASS' : 'FAIL'} | 连续通过 ${streak}/${log.requiredConsecutiveDays}`
  + (soakSatisfied(log) ? ' — 投产 soak 已满足' : ''),
)
if (note) console.log(`note: ${note}`)
