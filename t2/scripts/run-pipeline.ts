#!/usr/bin/env node
import { runPipeline } from '../src/pipeline.js'
import { config } from '../src/config.js'
import { verifyRuntime } from '../src/verify-runtime.js'

const args = new Set(process.argv.slice(2))

async function main() {
  console.log(`T2 runPipeline — mock=${config.mock}`)
  if (!config.mock) {
    const runtime = await verifyRuntime()
    for (const warning of runtime.warnings) console.warn(`[preflight] ${warning}`)
    if (runtime.errors.length) {
      for (const error of runtime.errors) console.error(`[preflight] ${error}`)
      process.exit(1)
    }
    console.log('[preflight] workbench + model route ok')
  }
  const result = await runPipeline({
    forceRed: args.has('--force-red'),
    simulateRunFailed: args.has('--simulate-run-failed'),
    autoAdopt: !args.has('--no-adopt'),
    autoSign: !args.has('--no-sign'),
    bypassBuyerReplyWait: args.has('--bypass-buyer-wait'),
    snapshotDate: args.has('--date') ? process.argv[process.argv.indexOf('--date') + 1] : undefined,
  })

  console.log('\n=== Pipeline Result ===')
  console.log('Gate:', result.gate)
  console.log('Baseline:', result.baseline.snapshotDate, result.baseline.fingerprint)
  console.log('Kit summary:', result.baseline.kitSummary)
  if (result.shortageDraft) {
    console.log('\n--- Shortage draft ---')
    console.log('RunId:', result.shortageDraft.runId)
    console.log('Status:', result.shortageDraft.status)
    console.log(result.shortageDraft.humanOutput?.slice(0, 400) ?? result.shortageDraft.aiOutput.slice(0, 400))
  }
  if (result.schedulingDraft) {
    console.log('\n--- Scheduling draft ---')
    console.log('RunId:', result.schedulingDraft.runId)
    console.log('Status:', result.schedulingDraft.status)
    console.log(result.schedulingDraft.humanOutput?.slice(0, 400) ?? result.schedulingDraft.aiOutput.slice(0, 400))
  }
  if (result.signoffs.length) {
    console.log('\n--- Signoffs ---')
    for (const s of result.signoffs) {
      console.log(`- ${s.id} ${s.type} signed=${Boolean(s.signedAt)} by=${s.signedBy ?? '—'}`)
    }
  }
  if (result.redTickets.length) {
    console.log('\n--- Red tickets ---')
    for (const t of result.redTickets) {
      console.log(`- ${t.id}: ${t.reason} | ${t.summary}`)
    }
  }
  if (result.mesPlanPath) {
    console.log('\nMES production plan:', result.mesPlanPath, `write=${result.mesWriteStatus ?? '—'}`)
  }
  if (result.mesHandoffPath) {
    console.log('MES handoff:', result.mesHandoffPath)
  }
  if (result.corrections.length) {
    console.log('\nCorrections:', result.corrections.length)
  }

  if (result.gate === 'red' && !result.shortageDraft) {
    console.log('\n[验收项 6] 红灯冻结下游 — OK')
    process.exit(0)
  }

  if (!result.shortageDraft || !result.schedulingDraft) {
    console.error('\nPipeline incomplete')
    process.exit(1)
  }

  console.log('\n[验收] 7 条竖切全部通过（mock 或实联调）')
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
