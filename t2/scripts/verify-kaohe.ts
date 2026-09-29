#!/usr/bin/env node
import { config } from '../src/config.js'
import { KaoheClient } from '../src/clients/kaohe-client.js'

async function main() {
  const kaohe = new KaoheClient(config.kaoheBaseUrl)
  const ok = await kaohe.health()
  if (!ok) {
    console.error(`kaohe-tool unreachable at ${config.kaoheBaseUrl}`)
    console.error('demo 模式将回落 demo/.v2data.js；T2_SOURCE=production 时缺源红灯。')
    process.exit(1)
  }

  const date = (await kaohe.detectDate()) ?? '2026-09-01'
  const rows = await kaohe.aggregate(date)
  console.log(`kaohe ok — date=${date} rows=${rows.length}`)
  if (rows.length === 0) {
    console.warn('WARN: aggregate returned 0 rows; T1 will still use v2 snapshot for kit/short')
  }
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
