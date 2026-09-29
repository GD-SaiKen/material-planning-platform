import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { config } from './config.js'
import { DshWorkbenchClient } from './clients/dsh-workbench-client.js'
import { needsCrossWeekSignoff } from './gate/scan.js'
import { writeMesHandoffStub } from './mes/handoff.js'
import { buildMesProductionPlan, writeMesProductionPlan } from './mes/plan.js'
import { writebackReceiptFromPlan } from './mes/writeback-receipt.js'
import { resolveMesWritePort } from './t1/mes-write-port.js'
import { buildSchedulingAgentBundle, buildShortageAgentBundle } from './t1/agent-slices.js'
import {
  agentFileContent,
  SCHEDULING_RUN_PROMPT,
  SHORTAGE_RUN_PROMPT,
} from './agent-prompts.js'
import { buildKitAnalysisMarkdown } from './t1/baseline.js'
import { GateStore } from './stores/gate-store.js'
import { SignOffStore } from './stores/signoff-store.js'
import { saveJson, storePath } from './stores/json-store.js'
import type { DraftRecord, PipelineResult } from './types.js'
import type { PipelineOptions } from './types.js'
import {
  publishStep03,
  publishStep04,
  publishSteps05And06AndIndex,
} from './workspace/flow-artifacts.js'

function idempotencyKey(runAt: string, agentId: string, stage: string, fingerprint: string): string {
  return createHash('sha256').update(`${runAt}|${agentId}|${stage}|${fingerprint}`).digest('hex').slice(0, 32)
}

async function persist(result: PipelineResult, failed: import('./types.js').LastFailed | null): Promise<PipelineResult> {
  await saveJson(storePath(config.dataDir, 'last-pipeline.json'), result)
  await saveJson(storePath(config.dataDir, 'last-failed.json'), failed)
  return result
}

export async function runPipelineAgentStages(
  baseline: import('./types.js').BaselinePackage,
  result: PipelineResult,
  options: PipelineOptions,
  runAt: string,
): Promise<PipelineResult> {
  const gateStore = new GateStore(config.dataDir)
  const signStore = new SignOffStore(config.dataDir)
  const workbench = new DshWorkbenchClient(
    config.dshWorkBaseUrl,
    process.env.DSH_WORKBENCH_COOKIE,
    config.mock,
    config.dshWorkbenchOrigin,
  )

  const stagingDir = join(config.dataDir, 'staging', runAt.replace(/[:.]/g, '-'))
  await mkdir(stagingDir, { recursive: true })
  await writeFile(join(stagingDir, 'baseline-package.md'), baseline.markdown, 'utf8')

  const shortageBundle = config.fullAgentRun
    ? buildShortageAgentBundle(baseline, agentFileContent(baseline.markdown, 'shortage'))
    : {
      primaryName: 'baseline-package.md',
      primaryContent: agentFileContent(baseline.markdown, 'shortage'),
      extras: [] as Array<{ fileName: string; content: string }>,
    }
  for (const extra of shortageBundle.extras) {
    await writeFile(join(stagingDir, extra.fileName), extra.content, 'utf8')
  }

  const shortageKey = idempotencyKey(runAt, config.agents.shortage, 'shortage', baseline.fingerprint)

  if (options.simulateRunFailed) {
    const ticket = {
      id: `red-run-${Date.now()}`,
      reason: 'run.failed 演示',
      runId: 'simulated-failed-run',
      agentVersion: `${config.agents.shortage}@mock`,
      summary: '欠料 Agent Run 失败，下游排产冻结',
      createdAt: new Date().toISOString(),
    }
    await gateStore.openRedTicket(ticket)
    result.gate = 'red'
    result.redTickets = await gateStore.listRedTickets()
    return persist(result, {
      at: new Date().toISOString(),
      kind: 'run.failed',
      snapshotDate: baseline.snapshotDate,
    })
  }

  let shortageRun: { runId: string; output: string; agentVersion?: string; status: string }
  try {
    shortageRun = await workbench.runAgent({
      agentId: config.agents.shortage,
      title: `欠料协同 ${baseline.snapshotDate}`,
      fileName: shortageBundle.primaryName,
      fileContent: shortageBundle.primaryContent,
      extraFiles: shortageBundle.extras,
      prompt: SHORTAGE_RUN_PROMPT,
      idempotencyKey: shortageKey,
    })
  } catch (err) {
    const ticket = {
      id: `red-run-${Date.now()}`,
      reason: 'run.failed',
      summary: err instanceof Error ? err.message : String(err),
      createdAt: new Date().toISOString(),
    }
    await gateStore.openRedTicket(ticket)
    result.gate = 'red'
    result.redTickets = await gateStore.listRedTickets()
    return persist(result, {
      at: new Date().toISOString(),
      kind: 'run.failed',
      snapshotDate: baseline.snapshotDate,
    })
  }

  if (shortageRun.status === 'failed') {
    const ticket = {
      id: `red-run-${Date.now()}`,
      reason: 'run.failed',
      runId: shortageRun.runId,
      agentVersion: shortageRun.agentVersion,
      summary: '欠料 Agent 返回失败状态',
      createdAt: new Date().toISOString(),
    }
    await gateStore.openRedTicket(ticket)
    result.gate = 'red'
    result.redTickets = await gateStore.listRedTickets()
    return persist(result, {
      at: new Date().toISOString(),
      kind: 'run.failed',
      snapshotDate: baseline.snapshotDate,
    })
  }

  const shortageDraft: DraftRecord = {
    id: `draft-shortage-${Date.now()}`,
    stage: 'shortage',
    runId: shortageRun.runId,
    agentId: config.agents.shortage,
    aiOutput: shortageRun.output,
    status: 'pending',
    createdAt: new Date().toISOString(),
  }
  await signStore.saveDraft(shortageDraft)
  if (options.autoAdopt ?? true) {
    await signStore.adoptDraft(shortageDraft.id)
    shortageDraft.status = 'adopted'
    shortageDraft.humanOutput = shortageDraft.aiOutput
  }
  result.shortageDraft = shortageDraft

  const shortageOutput = shortageDraft.humanOutput ?? shortageDraft.aiOutput
  await publishStep03(baseline, shortageOutput)

  const kitMarkdown = buildKitAnalysisMarkdown(baseline, shortageOutput)
  const schedulingBundle = config.fullAgentRun
    ? buildSchedulingAgentBundle(agentFileContent(kitMarkdown, 'scheduling'), baseline)
    : {
      primaryName: 'kit-analysis.md',
      primaryContent: agentFileContent(kitMarkdown, 'scheduling'),
      extras: [] as Array<{ fileName: string; content: string }>,
    }
  await writeFile(join(stagingDir, 'kit-analysis.md'), kitMarkdown, 'utf8')
  await publishStep04(baseline)
  for (const extra of schedulingBundle.extras) {
    await writeFile(join(stagingDir, extra.fileName), extra.content, 'utf8')
  }

  const schedulingKey = idempotencyKey(runAt, config.agents.scheduling, 'scheduling', baseline.fingerprint)
  let schedulingRun: { runId: string; output: string; agentVersion?: string; status: string }
  try {
    schedulingRun = await workbench.runAgent({
      agentId: config.agents.scheduling,
      title: `排产协同 ${baseline.snapshotDate}`,
      fileName: schedulingBundle.primaryName,
      fileContent: schedulingBundle.primaryContent,
      extraFiles: schedulingBundle.extras,
      prompt: SCHEDULING_RUN_PROMPT,
      idempotencyKey: schedulingKey,
    })
  } catch (err) {
    const ticket = {
      id: `red-run-${Date.now()}`,
      reason: 'run.failed',
      summary: err instanceof Error ? err.message : String(err),
      createdAt: new Date().toISOString(),
    }
    await gateStore.openRedTicket(ticket)
    result.gate = 'red'
    result.redTickets = await gateStore.listRedTickets()
    return persist(result, {
      at: new Date().toISOString(),
      kind: 'run.failed',
      snapshotDate: baseline.snapshotDate,
    })
  }
  if (schedulingRun.status === 'failed') {
    const ticket = {
      id: `red-run-${Date.now()}`,
      reason: 'run.failed',
      runId: schedulingRun.runId,
      agentVersion: schedulingRun.agentVersion,
      summary: '排产 Agent 返回失败状态，MES 写回冻结',
      createdAt: new Date().toISOString(),
    }
    await gateStore.openRedTicket(ticket)
    result.gate = 'red'
    result.redTickets = await gateStore.listRedTickets()
    return persist(result, {
      at: new Date().toISOString(),
      kind: 'run.failed',
      snapshotDate: baseline.snapshotDate,
    })
  }

  const schedulingDraft: DraftRecord = {
    id: `draft-scheduling-${Date.now()}`,
    stage: 'scheduling',
    runId: schedulingRun.runId,
    agentId: config.agents.scheduling,
    aiOutput: schedulingRun.output,
    status: 'pending',
    createdAt: new Date().toISOString(),
  }
  await signStore.saveDraft(schedulingDraft)

  if (needsCrossWeekSignoff(schedulingRun.output)) {
    const signoff = {
      id: `signoff-${Date.now()}`,
      type: 'cross_week' as const,
      description: '排产方案含跨周改期，需物控签字',
      required: true,
    }
    await signStore.requireSignoff(signoff)
    result.signoffs.push(signoff)
    if (options.autoSign ?? true) {
      await signStore.sign(signoff.id, 'mc-demo')
      signoff.signedBy = 'mc-demo'
      signoff.signedAt = new Date().toISOString()
    }
  }

  if (options.autoAdopt ?? true) {
    await signStore.adoptDraft(schedulingDraft.id)
    schedulingDraft.status = 'adopted'
    schedulingDraft.humanOutput = schedulingDraft.aiOutput
  }

  result.schedulingDraft = schedulingDraft
  result.signoffs = await signStore.listSignoffs()
  result.corrections = await signStore.listCorrections()

  const outputDir = join(config.repoRoot, 'output')
  const plan = buildMesProductionPlan(baseline, schedulingDraft)
  const mesWrite = await resolveMesWritePort().write(plan)
  if (mesWrite.writeStatus === 'written') plan.writeStatus = 'written'
  else if (mesWrite.writeStatus === 'pending_mes_api') plan.writeStatus = 'pending_mes_api'
  else if (mesWrite.writeStatus === 'failed') plan.writeStatus = 'failed'
  const planPaths = await writeMesProductionPlan(outputDir, plan)
  result.mesPlanPath = planPaths.jsonPath
  result.mesWriteStatus = mesWrite.writeStatus

  const receipt = writebackReceiptFromPlan(baseline, planPaths.jsonPath, plan.lines.length, mesWrite)
  await writeFile(join(stagingDir, 'writeback-receipt.md'), receipt, 'utf8')
  await writeFile(join(config.dataDir, 'writeback-receipt.md'), receipt, 'utf8')

  result.mesHandoffPath = await writeMesHandoffStub(outputDir, {
    runAt,
    baseline,
    shortage: shortageDraft,
    scheduling: schedulingDraft,
    signoffs: result.signoffs,
    mesPlanPath: planPaths.jsonPath,
    mesWriteStatus: mesWrite.writeStatus,
  })

  const schedulingOutput = schedulingDraft.humanOutput ?? schedulingDraft.aiOutput
  await publishSteps05And06AndIndex(
    baseline,
    plan,
    schedulingOutput,
    planPaths.jsonPath,
    mesWrite,
  )

  return persist(result, null)
}
