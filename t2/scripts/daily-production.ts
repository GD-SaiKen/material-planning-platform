#!/usr/bin/env node
/**
 * 跨平台日生产入口（与 daily-production.ps1 等价）。
 * production 默认：T2_SOURCE=production T2_MOCK=0（仅当未设置时）。
 */
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
process.env.T2_SOURCE ??= 'production'
process.env.T2_MOCK ??= '0'

function run(script: string): void {
  const r = spawnSync('npm', ['run', script], {
    cwd: root,
    stdio: 'inherit',
    shell: true,
    env: process.env,
  })
  if (r.status !== 0) process.exit(r.status ?? 1)
}

console.log(`[daily-production] T2_SOURCE=${process.env.T2_SOURCE} T2_MOCK=${process.env.T2_MOCK}`)
run('ingest-sources')
run('pipeline')
run('export-parity-report')
console.log('[daily-production] done')
