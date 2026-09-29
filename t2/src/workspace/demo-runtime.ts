import { config } from '../config.js'
import { runPipeline } from '../pipeline.js'
import { loadJson, storePath } from '../stores/json-store.js'
import type { PipelineResult } from '../types.js'
import { loadBuyerReplyWatch } from './buyer-reply-state.js'
import { startBuyerReplyWatchLoop, type WatchOutcome } from './buyer-reply-watch.js'
import { publishFlowIndex, publishStep01 } from './flow-artifacts.js'
import { outreachAllMappedBuyers } from './buyer-outreach.js'
import { parseShortRowsFromBaselineMarkdown } from './buyer-reply-sheet.js'

export type DemoReadyStatus = 'skipped' | 'already' | 'seeded'

/**
 * 演示前铺好 01/02。已有本空间 watch 状态则不覆盖 02（避免抹掉采购员已填回复）。
 */
export async function ensureWorkspaceDemoReady(): Promise<DemoReadyStatus> {
  if (!config.dshWorkspaceId || config.mock) return 'skipped'

  const state = await loadBuyerReplyWatch()
  if (state?.workspaceId === config.dshWorkspaceId && state.logicalFileId) {
    const last = await loadJson<PipelineResult | null>(
      storePath(config.dataDir, 'last-pipeline.json'),
      null,
    )
    if (last?.baseline && state.lastProcessedVersionNo === 0) {
      await publishStep01(last.baseline)
      await publishFlowIndex({
        '01': 'done',
        '02': 'waiting_buyer',
        '03': 'pending',
        '04': 'pending',
        '05': 'pending',
        '06': 'pending',
      }, last.baseline)
    }
    return 'already'
  }

  await runPipeline()
  return 'seeded'
}

function isStandbyMode(): boolean {
  return process.env.T2_STANDBY === '1' || process.env.T2_STANDBY === 'true'
}

export function startWorkspaceDemoRuntime(log: (msg: string) => void = console.log): { stop: () => void } {
  if (!config.dshWorkspaceId || config.mock) {
    log('工作台演示后台：未配置空间或当前为 mock，跳过铺表与轮询')
    return { stop() { /* noop */ } }
  }

  let stopWatch = () => { /* filled after start */ }
  void (async () => {
    if (isStandbyMode()) {
      log('T2 待命模式：不自动铺表/代开催办，请在工作台团队空间点击「发起今日欠料催办」')
    } else {
      try {
        const status = await ensureWorkspaceDemoReady()
        const last = await loadJson<PipelineResult | null>(
          storePath(config.dataDir, 'last-pipeline.json'),
          null,
        )
        if (last?.baseline) {
          const short = parseShortRowsFromBaselineMarkdown(last.baseline.markdown)
          await outreachAllMappedBuyers(last.baseline, short)
          log('工作台演示后台：已按采购员代开欠料催办会话（会话内回复，不再依赖全员 02 表）')
        } else if (status === 'seeded') {
          log('工作台演示后台：已上传 01/02 与流程索引（物控留痕），等待会话内采购回复')
        } else {
          log('工作台演示后台：继续轮询物控侧 02 版本（采购员入口已改为会话催办）')
        }
      } catch (err) {
        log(`工作台演示后台：铺表失败 ${err instanceof Error ? err.message : String(err)}`)
      }
    }
    const handle = startBuyerReplyWatchLoop({
      onTick(outcome: WatchOutcome) {
        if (outcome === 'unchanged') return
        log(`工作台演示后台：watch ${outcome}`)
      },
      onError(err: unknown) {
        log(`工作台演示后台：watch 失败 ${err instanceof Error ? err.message : String(err)}`)
      },
    })
    stopWatch = handle.stop
  })()

  return {
    stop() {
      stopWatch()
    },
  }
}
