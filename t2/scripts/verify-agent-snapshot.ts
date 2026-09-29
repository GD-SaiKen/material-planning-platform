#!/usr/bin/env node
/**
 * 快照竖切验收：欠料 Agent 读窄化 baseline-package.md，正文应引用真实料号。
 * 需 T2_MOCK=0、DSH_WORKBENCH_COOKIE、dsh-work 与 DeepSeek 凭据可用。
 */
import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { config } from '../src/config.js'
import { narrowBaselineMarkdown, SHORTAGE_RUN_PROMPT } from '../src/agent-prompts.js'
import { buildBaselineFromV2Data } from '../src/t1/baseline.js'
import { DshWorkbenchClient } from '../src/clients/dsh-workbench-client.js'
import { verifyRuntime } from '../src/verify-runtime.js'

const SAMPLE_MATERIAL = '101218-003G59G81'

async function main() {
  if (config.mock) {
    console.error('Set T2_MOCK=0 for real agent verification')
    process.exit(1)
  }

  const preflight = await verifyRuntime()
  for (const w of preflight.warnings) console.warn(`[warn] ${w}`)
  if (preflight.errors.length) {
    for (const e of preflight.errors) console.error(`[error] ${e}`)
    process.exit(1)
  }

  const stagingSample = join(
    config.dataDir,
    'staging',
    '2026-09-11T08-01-19-249Z',
    'baseline-package.md',
  )
  let markdown: string
  try {
    markdown = await readFile(stagingSample, 'utf8')
  } catch {
    const baseline = await buildBaselineFromV2Data('2026-09-01')
    markdown = baseline.markdown
  }
  const fileContent = narrowBaselineMarkdown(markdown)

  const workbench = new DshWorkbenchClient(
    config.dshWorkBaseUrl,
    process.env.DSH_WORKBENCH_COOKIE,
    false,
    config.dshWorkbenchOrigin,
  )

  console.log('Running shortage-collaborator with narrow baseline snapshot…')
  const run = await workbench.runAgent({
    agentId: config.agents.shortage,
    title: '快照竖切验收',
    fileName: 'baseline-package.md',
    fileContent,
    prompt: SHORTAGE_RUN_PROMPT,
    idempotencyKey: `verify-snapshot-${Date.now()}`,
  })

  console.log('Status:', run.status)
  console.log('Agent version:', run.agentVersion ?? '—')
  console.log('RunId:', run.runId)

  if (run.status !== 'succeeded') {
    console.error('Run did not succeed. Check dsh-work run_events for RUN_TIMEOUT / model errors.')
    process.exit(1)
  }

  const output = run.output ?? ''
  if (!output.includes(SAMPLE_MATERIAL)) {
    console.error(`Expected output to cite snapshot material ${SAMPLE_MATERIAL}`)
    console.error('Output preview:', output.slice(0, 500))
    process.exit(1)
  }

  console.log('OK: assistant cited real snapshot material from baseline-package.md')
  console.log(output.slice(0, 600))
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
