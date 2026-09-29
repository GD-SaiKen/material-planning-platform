import { exportParityReport } from '../src/parity/export-report.js'

const date = process.argv[2] ?? new Date().toISOString().slice(0, 10)
const out = await exportParityReport(date)
console.log(`parity report: ${out}`)
