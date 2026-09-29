import { config } from '../config.js'
import { mesApiBase, mesApiConfigured } from './lightmes-http.js'

export interface LightMesItCheckItem {
  id: string
  label: string
  ok: boolean
  detail: string
}

/** IT 对接清单（OpenAPI 未声明 securitySchemes，现场以 IT 文档为准）。 */
export function evaluateLightMesItReadiness(): LightMesItCheckItem[] {
  const items: LightMesItCheckItem[] = []

  items.push({
    id: 'base_url',
    label: 'MES_API_BASE_URL',
    ok: true,
    detail: config.mesApiBaseUrl?.trim() || `未设时将使用 ${mesApiBase()}`,
  })

  const hasAuth = Boolean(
    (config.mesAuthHeaderName?.trim() && config.mesAuthHeaderValue?.trim())
    || config.mesApiToken?.trim()
    || config.mesApiKey?.trim(),
  )
  items.push({
    id: 'auth',
    label: '鉴权（MES_AUTH_HEADER_* / TOKEN / KEY）',
    ok: hasAuth,
    detail: hasAuth ? '已配置至少一种鉴权' : '待 IT 提供 API Key 或自定义 Header',
  })

  items.push({
    id: 'tid',
    label: 'MES_TID 团队 ID',
    ok: config.mesTid != null && !Number.isNaN(config.mesTid),
    detail: config.mesTid != null ? String(config.mesTid) : '未配置（多数开放接口 DTO 需要 tid）',
  })

  items.push({
    id: 'line_map',
    label: '线体 departmentName 对照',
    ok: Boolean(config.mesLineDepartmentSp?.trim() && config.mesLineDepartmentBc?.trim() && config.mesLineDepartmentLp?.trim()),
    detail: '写回 importProductionLineTasks 需要 MES_LINE_DEPARTMENT_SP/BC/LP',
  })

  items.push({
    id: 'write_gate',
    label: 'MES 写回开关',
    ok: !config.mesWriteEnabled || config.mesImportLineTasksAllowed,
    detail: config.mesWriteEnabled
      ? (config.mesImportLineTasksAllowed ? 'MES_WRITE_ENABLED=1 且已确认 importProductionLineTasks' : '写开关已开但未确认写接口')
      : '写回关闭（仅落盘 plan，writeStatus=pending_mes_api）',
  })

  items.push({
    id: 'api_configured',
    label: '生产读 API',
    ok: mesApiConfigured(),
    detail: 'T1 将调用 selectWorkorderTaskActionStatistics，不再使用 /shift-output',
  })

  return items
}

export function lightMesItBlockingIssues(): string[] {
  return evaluateLightMesItReadiness()
    .filter(i => !i.ok && ['auth', 'tid'].includes(i.id))
    .map(i => `${i.label}: ${i.detail}`)
}
