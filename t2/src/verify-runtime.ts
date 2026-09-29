import { config } from './config.js'
import { DshAdminClient } from './clients/dsh-admin-client.js'
import { DshWorkbenchClient } from './clients/dsh-workbench-client.js'
import { KaoheClient } from './clients/kaohe-client.js'

export interface RuntimeVerification {
  workbenchOk: boolean
  modelRouteOk: boolean
  kaoheOk: boolean
  modelRoute?: { routeId: string; enabled?: boolean; providerKey?: string; modelKey?: string }
  errors: string[]
  warnings: string[]
}

export async function verifyRuntime(): Promise<RuntimeVerification> {
  const errors: string[] = []
  const warnings: string[] = []

  const workbenchCookie = process.env.DSH_WORKBENCH_COOKIE?.trim()
  if (!workbenchCookie) {
    errors.push('DSH_WORKBENCH_COOKIE is required for real pipeline (run npm run obtain-workbench-cookie)')
  }
  const workbench = new DshWorkbenchClient(
    config.dshWorkBaseUrl,
    workbenchCookie,
    false,
    config.dshWorkbenchOrigin,
  )
  const workbenchOk = workbenchCookie ? await workbench.health() : false
  if (workbenchCookie && !workbenchOk) {
    errors.push('dsh-work workbench session invalid or expired — refresh DSH_WORKBENCH_COOKIE')
  }

  let modelRouteOk = false
  let modelRoute: RuntimeVerification['modelRoute']
  const adminCookie = process.env.DSH_ADMIN_COOKIE?.trim()
  if (!adminCookie) {
    warnings.push('DSH_ADMIN_COOKIE not set — skipping default model route check')
  } else {
    try {
      const admin = new DshAdminClient(config.dshWorkBaseUrl, adminCookie, config.dshAdminOrigin)
      modelRoute = await admin.resolveModelRoute('default')
      modelRouteOk = Boolean(modelRoute.routeId)
      if (!modelRouteOk) {
        errors.push('default model route not configured in dsh-work admin')
      }
    } catch (err) {
      errors.push(`model route resolve failed: ${err instanceof Error ? err.message : String(err)}`)
    }
  }

  const kaohe = new KaoheClient(config.kaoheBaseUrl)
  const kaoheOk = await kaohe.health()
  if (!kaoheOk) {
    warnings.push(`kaohe-tool unreachable at ${config.kaoheBaseUrl} — pipeline will use 9/1 demo baseline for 11 行`)
  }

  return {
    workbenchOk,
    modelRouteOk: adminCookie ? modelRouteOk : true,
    kaoheOk,
    modelRoute,
    errors,
    warnings,
  }
}
