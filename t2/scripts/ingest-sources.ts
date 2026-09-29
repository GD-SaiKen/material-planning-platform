#!/usr/bin/env node
import { config } from '../src/config.js'
import { ingestDailySources } from '../src/t1/ingest.js'

async function main() {
  const date = process.argv[2] ?? new Date().toISOString().slice(0, 10)
  console.log(`T1 ingest — production=${config.isProduction} date=${date}`)
  if (!config.isProduction) {
    console.log('跳过：仅 T2_SOURCE=production 且 T2_MOCK≠1 时执行自动取数')
    return
  }
  const result = await ingestDailySources(date)
  console.log(JSON.stringify(result, null, 2))
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
