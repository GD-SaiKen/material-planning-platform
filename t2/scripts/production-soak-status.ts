import {
  consecutivePassDays,
  loadSoakLog,
  soakSatisfied,
} from '../src/parity/production-soak.js'

const log = await loadSoakLog()
const streak = consecutivePassDays(log.records)
console.log(`required: ${log.requiredConsecutiveDays} consecutive pass days`)
console.log(`current streak: ${streak}`)
console.log(`satisfied: ${soakSatisfied(log) ? 'yes' : 'no'}`)
console.log('recent records:')
for (const r of log.records.slice(-10)) {
  console.log(`  ${r.date} ${r.pass ? 'PASS' : 'FAIL'} gate=${r.gate ?? '—'} ${r.note ?? ''}`)
}
