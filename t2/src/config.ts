import { resolve, dirname } from 'node:path'

import { fileURLToPath } from 'node:url'



import { loadT2Env } from './load-env.js'



loadT2Env()



const defaultRepoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')

const t2Root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

const defaultDataDir = resolve(t2Root, 'data')

// 欠料全集为伞形仓库：日考核工具与 t2 同仓，inbox 直接取仓内 kaohe-tool/inbox。
// Docker 交付态（kaohe-tool/data/inbox 挂卷）请用 KAOHE_INBOX_DIR 显式覆盖。
const defaultKaoheInbox = resolve(defaultRepoRoot, 'kaohe-tool', 'inbox')



export const config = {

  get repoRoot() {
    const override = process.env.T2_REPO_ROOT?.trim()
    return override || defaultRepoRoot
  },

  t2Root,

  get kaoheBaseUrl() { return process.env.KAOHE_BASE_URL ?? 'http://127.0.0.1:8760' },

  get t2Port() { return Number(process.env.T2_PORT ?? '8790') },

  get dshWorkBaseUrl() { return process.env.DSH_WORK_BASE_URL ?? 'http://127.0.0.1:4190' },

  get dshAdminOrigin() { return process.env.DSH_ADMIN_ORIGIN ?? 'http://localhost:4180' },

  get dshWorkbenchOrigin() { return process.env.DSH_WORKBENCH_ORIGIN ?? 'http://localhost:4174' },

  /** 团队工作空间 ID（欠料回复表 + 通知）；个人空间无通知面 */
  get dshWorkspaceId() { return process.env.DSH_WORKSPACE_ID?.trim() || '' },

  get t2IntegrationKey() { return process.env.T2_INTEGRATION_KEY?.trim() || '' },

  get t2Standby() {
    return process.env.T2_STANDBY === '1' || process.env.T2_STANDBY === 'true'
  },

  get t2ListenHost() { return process.env.T2_LISTEN_HOST?.trim() || '127.0.0.1' },

  get dshShortageAgentMemberId() { return process.env.DSH_SHORTAGE_AGENT_MEMBER_ID?.trim() || '' },

  get buyerWorkbenchUserIds(): Map<string, string> {
    const raw = process.env.T2_BUYER_OUTREACH?.trim()
    const map = new Map<string, string>()
    if (!raw) return map
    for (const part of raw.split(',')) {
      const sep = part.indexOf(':')
      if (sep <= 0) continue
      const name = part.slice(0, sep).trim()
      const userId = part.slice(sep + 1).trim()
      if (name && userId) map.set(name, userId)
    }
    return map
  },

  get dataDir() { return process.env.T2_DATA_DIR ?? defaultDataDir },

  get mock() { return process.env.T2_MOCK === '1' || process.argv.includes('--mock') },

  /** demo：允许 v2 快照；production：必须实源 + T1 取数 */

  get sourceMode() { return (process.env.T2_SOURCE ?? 'demo').toLowerCase() },

  get isProduction() { return this.sourceMode === 'production' && !this.mock },

  /** 生产默认全量跑 Agent；demo 可 T2_FULL_RUN=0 走竖切裁剪 */

  get fullAgentRun() {

    if (process.env.T2_FULL_RUN === '0') return false

    if (process.env.T2_FULL_RUN === '1') return true

    return this.isProduction

  },

  get schedulingDefaultTier(): 'conservative' | 'balanced' | 'aggressive' {

    const t = (process.env.T2_SCHEDULING_TIER ?? 'balanced').toLowerCase()

    if (t === 'conservative' || t === 'aggressive') return t

    return 'balanced'

  },

  get kaoheInboxDir() { return process.env.KAOHE_INBOX_DIR ?? defaultKaoheInbox },

  get t1StagingDir() { return resolve(this.dataDir, 't1-staging') },

  get t1FetchTimeoutMs() { return Number(process.env.T1_FETCH_TIMEOUT_MS ?? '120000') },

  get mesApiBaseUrl() { return process.env.MES_API_BASE_URL ?? '' },

  get mesApiKey() { return process.env.MES_API_KEY ?? '' },

  get mesApiToken() { return process.env.MES_API_TOKEN ?? '' },

  get mesAuthHeaderName() { return process.env.MES_AUTH_HEADER_NAME ?? '' },

  get mesAuthHeaderValue() { return process.env.MES_AUTH_HEADER_VALUE ?? '' },

  get mesTid() {
    const raw = process.env.MES_TID?.trim()
    if (!raw) return undefined
    const n = Number(raw)
    return Number.isFinite(n) ? n : undefined
  },

  get mesLineDepartmentSp() { return process.env.MES_LINE_DEPARTMENT_SP ?? '' },

  get mesLineDepartmentBc() { return process.env.MES_LINE_DEPARTMENT_BC ?? '' },

  get mesLineDepartmentLp() { return process.env.MES_LINE_DEPARTMENT_LP ?? '' },

  get mesLineDepartmentDefault() { return process.env.MES_LINE_DEPARTMENT_DEFAULT ?? '' },

  get mesWriteEnabled() { return process.env.MES_WRITE_ENABLED === '1' },

  get mesImportLineTasksAllowed() { return process.env.MES_IMPORT_LINE_TASKS_ALLOWED === '1' },

  get erpReportUrl() { return process.env.ERP_REPORT_URL ?? '' },

  get erpReportUser() { return process.env.ERP_REPORT_USER ?? '' },

  get erpReportPassword() { return process.env.ERP_REPORT_PASSWORD ?? '' },

  get erpQlbgPath() { return process.env.ERP_QLBG_PATH ?? '' },

  get erpSqlDsn() { return process.env.ERP_SQL_DSN ?? '' },

  get tuyinWatchDir() { return process.env.TUYIN_WATCH_DIR ?? '' },

  get masterCapacityPath() { return process.env.MASTER_CAPACITY_PATH ?? '' },

  agents: {

    shortage: 'shortage-collaborator',

    scheduling: 'scheduling-collaborator',

  },

  skillNames: {

    shortage: '欠料协同执行',

    scheduling: '排产协同执行',

  },

  tools: ['read@1.0.0'],

  roleIds: ['role-employee', 'role-platform-admin'],

  dataScopes: ['enterprise:authorized', 'workspace:authorized'],

}


