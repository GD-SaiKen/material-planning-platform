#!/usr/bin/env node
/**
 * 核对欠料/排产 Agent 超时与 read/glob/grep 审批策略（需本机 docker dsh-work-postgres）。
 */
import { execSync } from 'node:child_process'

function psql(query: string): string {
  return execSync(
    `docker exec dsh-work-postgres psql -U dsh_work -d dsh_work -t -A -c "${query.replace(/"/g, '\\"')}"`,
    { encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'] },
  ).trim()
}

async function main() {
  try {
    const tools = psql(
      "select id, approval_policy from tools where id in ('read','glob','grep') order by id",
    )
    console.log('Tools (expect approval_policy=none for each):')
    console.log(tools || '(no rows — is docker up?)')

    const agents = psql(
      "select a.id || '|' || av.version || '|' || av.timeout_seconds from agents a "
      + "join agent_versions av on av.id = a.active_version_id "
      + "where a.id in ('shortage-collaborator','scheduling-collaborator')",
    )
    console.log('\nActive agents (expect timeout_seconds >= 600 after publish):')
    console.log(agents || '(no rows)')
  } catch (err) {
    console.error('docker exec failed — start dsh-work-postgres or run publish-agents first')
    console.error(err instanceof Error ? err.message : err)
    process.exit(1)
  }
}

main()
