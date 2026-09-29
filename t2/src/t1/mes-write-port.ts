import type { MesProductionPlan, MesPlanLine } from '../mes/plan.js'
import { config } from '../config.js'
import { lightMesPost } from './lightmes-http.js'

export type MesWriteStatus = 'written' | 'pending_mes_api' | 'failed'

export interface MesWriteResult {
  writeStatus: MesWriteStatus
  message: string
  mesOrderIds?: string[]
}

export interface MesWritePort {
  write(plan: MesProductionPlan): Promise<MesWriteResult>
}

export class PendingMesWritePort implements MesWritePort {
  async write(plan: MesProductionPlan): Promise<MesWriteResult> {
    return {
      writeStatus: 'pending_mes_api',
      message: `排产计划 ${plan.planDate} 共 ${plan.lines.length} 行已落盘，待 MES 写口接入`,
    }
  }
}

const IMPORT_PATH = '/open/xiangbnController/importProductionLineTasks'

function departmentForLine(line: MesPlanLine['line']): string | null {
  if (line === 'SP') return config.mesLineDepartmentSp?.trim() || null
  if (line === 'BC') return config.mesLineDepartmentBc?.trim() || null
  if (line === 'LP') return config.mesLineDepartmentLp?.trim() || null
  return config.mesLineDepartmentDefault?.trim() || null
}

function schedulableLines(plan: MesProductionPlan): MesPlanLine[] {
  return plan.lines.filter(l => l.status === 'scheduled' && l.suggestedStartDate && l.quantity > 0)
}

export class LightMesImportLineTasksPort implements MesWritePort {
  async write(plan: MesProductionPlan): Promise<MesWriteResult> {
    const lines = schedulableLines(plan)
    if (lines.length === 0) {
      return { writeStatus: 'failed', message: '无可写回 MES 的已排工单（无日期或数量为 0）' }
    }
    if (config.mesTid == null) {
      return { writeStatus: 'failed', message: 'MES_TID 未配置，无法调用 importProductionLineTasks' }
    }

    const byDept = new Map<string, MesPlanLine[]>()
    for (const line of lines) {
      const dept = departmentForLine(line.line)
      if (!dept) {
        return {
          writeStatus: 'failed',
          message: `工单 ${line.workOrder} 线体 ${line.line} 无 departmentName 映射（MES_LINE_DEPARTMENT_*）`,
        }
      }
      const bucket = byDept.get(dept) ?? []
      bucket.push(line)
      byDept.set(dept, bucket)
    }

    const workOrders: string[] = []
    for (const [departmentName, bucket] of byDept) {
      const body = {
        departmentName,
        tid: config.mesTid,
        importProductionLineTasksList: bucket.map(l => ({
          tid: config.mesTid,
          workOrderNo: l.workOrder,
          planQty: l.quantity,
          planStartTime: l.suggestedStartDate,
        })),
      }
      await lightMesPost<unknown>(IMPORT_PATH, body)
      workOrders.push(...bucket.map(b => b.workOrder))
    }

    return {
      writeStatus: 'written',
      message: `已调用 importProductionLineTasks，${workOrders.length} 行`,
      mesOrderIds: workOrders,
    }
  }
}

export function resolveMesWritePort(): MesWritePort {
  if (config.mesWriteEnabled && config.mesImportLineTasksAllowed) {
    return new LightMesImportLineTasksPort()
  }
  return new PendingMesWritePort()
}
