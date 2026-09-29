#!/usr/bin/env node
import { evaluateLightMesItReadiness, lightMesItBlockingIssues } from '../src/t1/lightmes-it.js'
import { describeMesApiEndpoint } from '../src/t1/mes-client.js'

async function main() {
  console.log('LightMES IT 就绪检查\n')
  console.log('读接口:', describeMesApiEndpoint())
  const items = evaluateLightMesItReadiness()
  for (const item of items) {
    console.log(`${item.ok ? 'OK' : '!!'} [${item.id}] ${item.label}`)
    console.log(`    ${item.detail}`)
  }
  const blockers = lightMesItBlockingIssues()
  if (blockers.length) {
    console.error('\n阻塞项（生产读 API 前需 IT 补齐）:')
    for (const b of blockers) console.error(`- ${b}`)
    process.exit(1)
  }
  console.log('\n非阻塞项已列出；可继续配置 ERP/涂印 后跑 ingest。')
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
