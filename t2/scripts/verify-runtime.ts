#!/usr/bin/env node
import { config } from '../src/config.js'
import { verifyRuntime } from '../src/verify-runtime.js'

async function main() {
  if (config.mock) {
    console.log('[mock] skip runtime verification — set T2_MOCK=0 to verify dsh-work + kaohe')
    return
  }

  const result = await verifyRuntime()
  console.log('Workbench session:', result.workbenchOk ? 'ok' : 'missing/invalid')
  console.log('Default model route:', result.modelRouteOk ? 'ok' : 'failed', result.modelRoute ?? '')
  console.log('kaohe-tool:', result.kaoheOk ? 'ok' : 'unreachable (demo fallback)')
  for (const warning of result.warnings) console.warn('WARN:', warning)
  for (const error of result.errors) console.error('ERROR:', error)

  if (result.errors.length) process.exit(1)
  console.log('Runtime verification passed')
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
