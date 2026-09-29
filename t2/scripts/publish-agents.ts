#!/usr/bin/env node
import { config } from '../src/config.js'
import { DshAdminClient } from '../src/clients/dsh-admin-client.js'

async function main() {
  if (config.mock) {
    console.log('[mock] skip publish-agents — set T2_MOCK=0 and DSH_ADMIN_COOKIE in t2/.env to publish for real')
    return
  }

  const cookie = process.env.DSH_ADMIN_COOKIE
  if (!cookie?.trim()) {
    console.error('DSH_ADMIN_COOKIE is required. Log in at http://localhost:4180 and copy dsh_work_admin_session from DevTools.')
    process.exit(1)
  }

  const client = new DshAdminClient(config.dshWorkBaseUrl, cookie, config.dshAdminOrigin)
  const healthy = await client.health()
  if (!healthy) {
    console.error('dsh-work admin API unreachable. Ensure PostgreSQL+DSH are running and DSH_ADMIN_COOKIE is set.')
    process.exit(1)
  }

  const result = await client.publishFromRepo()
  console.log('Published skills:', result.skills)
  console.log('Published agents:', result.agents)
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
