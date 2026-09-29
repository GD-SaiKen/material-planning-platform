import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { SCHEDULING_RUN_PROMPT, SHORTAGE_RUN_PROMPT } from '../agent-prompts.js'
import { config } from '../config.js'
import { httpJson } from '../http-json.js'

interface Envelope<T> {
  data: T
  meta?: { requestId?: string }
}

export interface PublishedSkill {
  skillId: string
  version: string
}

export interface PublishedAgent {
  agentId: string
  version: string
}

interface SkillRow {
  id: string
  name: string
  version: string
  activeVersion?: string
  status: string
}

interface AgentRow {
  id: string
  name: string
  version: string
  status: string
  owner: string
  department: string
}

interface WorkspaceToolRow {
  id: string
  version: string
  status: string
}

interface ToolCatalogRow {
  id: string
  status: 'ready' | 'installed' | 'unavailable'
  availabilityMessage?: string
  defaultApprovalPolicy?: 'none' | 'sensitive' | 'always'
}

const workspaceToolPolicy = {
  allowedRoles: ['普通员工', '平台管理员'],
  dataScopes: ['workspace:authorized', 'enterprise:authorized'],
  approvalPolicy: 'none' as const,
}

function toolRefBaseId(ref: string): string {
  const at = ref.indexOf('@')
  return at >= 0 ? ref.slice(0, at) : ref
}

export interface DshAdminClientOptions {
  baseUrl: string
  cookie?: string
  origin?: string
}

function parseSkillMd(raw: string): { category: string; description: string; instructions: string; testPrompt: string } {
  const category = raw.match(/## 分类\s*\n([^\n]+)/)?.[1]?.trim() ?? '供应链'
  const description = raw.match(/## 说明\s*\n([^\n#]+)/)?.[1]?.trim() ?? '欠料协同执行指令'
  const instructions = raw.match(/## 执行指令\s*\n([\s\S]*?)(?=\n## |$)/)?.[1]?.trim() ?? raw
  const testPrompt = raw.match(/## 典型问题\s*\n([^\n#]+)/)?.[1]?.trim() ?? '根据基线包生成草稿。'
  return { category, description, instructions, testPrompt }
}

function normalizeAdminCookie(raw?: string): string | undefined {
  const value = raw?.trim()
  if (!value) return undefined
  if (value.includes('=')) return value
  return `dsh_work_admin_session=${value}`
}

export class DshAdminClient {
  private readonly baseUrl: string
  private readonly cookie?: string
  private readonly origin: string

  constructor(baseUrl: string, cookie?: string, origin?: string) {
    this.baseUrl = baseUrl
    this.cookie = normalizeAdminCookie(cookie)
    this.origin = origin ?? config.dshAdminOrigin
  }

  static fromOptions(options: DshAdminClientOptions): DshAdminClient {
    return new DshAdminClient(options.baseUrl, options.cookie, options.origin)
  }

  private portalHost(): string {
    try {
      return new URL(this.origin).host
    } catch {
      return 'localhost:4180'
    }
  }

  private headers(method: string, json = true): Record<string, string> {
    const h: Record<string, string> = { Host: this.portalHost() }
    if (json) h['Content-Type'] = 'application/json'
    if (this.cookie) h.Cookie = this.cookie
    if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
      h.Origin = this.origin
    }
    return h
  }

  private async request<T>(method: string, path: string, body?: unknown): Promise<T> {
    const res = await httpJson<Envelope<T> | { error?: { message?: string } }>(
      `${this.baseUrl}${path}`,
      {
        method,
        headers: this.headers(method, body !== undefined),
        body,
      },
    )
    if (res.status < 200 || res.status >= 300) {
      const msg = (res.data as { error?: { message?: string } }).error?.message
        ?? JSON.stringify(res.data).slice(0, 200)
      throw new Error(`dsh admin ${path} failed ${res.status}: ${msg}`)
    }
    return (res.data as Envelope<T>).data
  }

  async health(): Promise<boolean> {
    try {
      await this.request('GET', '/api/admin/v1/health')
      return true
    } catch {
      return false
    }
  }

  async listSkills(): Promise<SkillRow[]> {
    return this.request<SkillRow[]>('GET', '/api/admin/v1/skills')
  }

  async listAgents(): Promise<AgentRow[]> {
    return this.request<AgentRow[]>('GET', '/api/admin/v1/agents')
  }

  async listWorkspaceTools(): Promise<WorkspaceToolRow[]> {
    return this.request<WorkspaceToolRow[]>('GET', '/api/admin/v1/tools')
  }

  async getToolCatalog(): Promise<ToolCatalogRow[]> {
    return this.request<ToolCatalogRow[]>('GET', '/api/admin/v1/tools/catalog')
  }

  async addWorkspaceTool(catalogId: string): Promise<{ id: string }> {
    return this.request<{ id: string }>('POST', '/api/admin/v1/tools', {
      catalogId,
      ...workspaceToolPolicy,
    })
  }

  async checkConnector(connectorId = 'connector-dsh-workspace'): Promise<unknown> {
    return this.request('POST', '/api/admin/v1/connectors/check', { connectorId })
  }

  /** 确保 config.tools 中的平台工具已安装且为 available，否则尝试从 Runtime 目录添加。 */
  async ensureWorkspaceTools(toolRefs: readonly string[] = config.tools): Promise<void> {
    const requiredIds = [...new Set(toolRefs.map(toolRefBaseId))]
    let installed = await this.listWorkspaceTools()
    const missing = () => requiredIds.filter(id => {
      const row = installed.find(tool => tool.id === id)
      return !row || row.status !== 'available'
    })

    if (missing().length === 0) return

    const catalog = await this.getToolCatalog()
    const catalogById = new Map(catalog.map(entry => [entry.id, entry]))

    for (const toolId of missing()) {
      const candidate = catalogById.get(toolId)
      if (!candidate) {
        throw new Error(`DSH 工具目录中不存在「${toolId}」。请确认 Runtime 已发布 read/glob/grep。`)
      }
      if (candidate.status === 'installed') {
        const row = installed.find(tool => tool.id === toolId)
        if (row?.status === 'available') continue
        throw new Error(`工具「${toolId}」已登记但状态为 ${row?.status ?? '未知'}，无法授权给 Skill/Agent。`)
      }
      if (candidate.status !== 'ready') {
        try {
          await this.checkConnector()
        } catch {
          // 仅用于触发连接器探测，失败信息以 catalog 为准。
        }
        throw new Error(
          `无法添加工具「${toolId}」：${candidate.availabilityMessage ?? candidate.status}。`
          + ' 请重启 dsh-work-server，确认容器内 runtime-tools.json 含 read/glob/grep，且 Runtime 健康。',
        )
      }
      try {
        await this.addWorkspaceTool(toolId)
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error)
        if (!message.includes('已存在')) throw error
      }
    }

    installed = await this.listWorkspaceTools()
    const stillMissing = missing()
    if (stillMissing.length) {
      throw new Error(`发布后仍缺少可用工具：${stillMissing.join(', ')}`)
    }
  }

  async createSkill(input: {
    name: string
    category: string
    description: string
    instructions: string
    toolIds: string[]
    testPrompt: string
  }): Promise<{ skill: { id: string; version: string } }> {
    return this.request('POST', '/api/admin/v1/skills', input)
  }

  async updateSkill(input: {
    skillId: string
    name: string
    category: string
    description: string
    instructions: string
    toolIds: string[]
    testPrompt: string
  }): Promise<{ skill: { id: string; version: string } }> {
    const data = await this.request<{ skill: { id: string; version: string } }>('PATCH', '/api/admin/v1/skills', input)
    return data
  }

  async testSkill(skillId: string, prompt?: string): Promise<unknown> {
    return this.request('POST', '/api/admin/v1/skills/test', { skillId, prompt })
  }

  async publishSkill(skillId: string): Promise<unknown> {
    return this.request('PATCH', '/api/admin/v1/skills/status', { skillId, status: 'published' })
  }

  async createAgent(input: Record<string, unknown>): Promise<{ agent: { id: string; version: string } }> {
    return this.request('POST', '/api/admin/v1/agents', input)
  }

  async updateAgentDraft(input: Record<string, unknown>): Promise<{ agent: { id: string; version: string } }> {
    return this.request('PATCH', '/api/admin/v1/agents/draft', input)
  }

  async testAgent(agentId: string, prompt: string): Promise<unknown> {
    return this.request('POST', '/api/admin/v1/agents/test', { agentId, prompt })
  }

  async publishAgent(agentId: string): Promise<unknown> {
    return this.request('PATCH', '/api/admin/v1/agents/status', { agentId, status: 'published' })
  }

  async resolveModelRoute(routeKey = 'default'): Promise<{ routeId: string; enabled?: boolean; providerKey?: string; modelKey?: string }> {
    return this.request('POST', '/api/admin/v1/model-routes/resolve', { routeKey })
  }

  private async upsertSkill(input: {
    name: string
    category: string
    description: string
    instructions: string
    toolIds: string[]
    testPrompt: string
  }): Promise<{ skillId: string; version: string }> {
    const existing = (await this.listSkills()).find(skill => skill.name === input.name)
    let skillId: string
    let version: string

    if (existing) {
      const updated = await this.updateSkill({ skillId: existing.id, ...input })
      skillId = updated.skill.id
      version = updated.skill.version
    } else {
      const created = await this.createSkill(input)
      skillId = created.skill.id
      version = created.skill.version
    }

    await this.testSkill(skillId, input.testPrompt)
    await this.publishSkill(skillId)
    return { skillId, version }
  }

  private async upsertAgent(input: {
    id: string
    name: string
    description: string
    systemPrompt: string
    examplePrompts: string[]
    skills: string[]
    testPrompt: string
  }): Promise<{ agentId: string; version: string }> {
    const agentBase = {
      owner: 'T2',
      department: '物控',
      visibility: '全体试点员工',
      welcomeMessage: '',
      roleIds: config.roleIds,
      dataScopes: config.dataScopes,
      maxTokens: 8000,
      timeoutSeconds: 600,
      tools: config.tools,
      changeSummary: '快照竖切：收窄提示与 600s 超时',
      name: input.name,
      description: input.description,
      examplePrompts: input.examplePrompts,
      systemPrompt: input.systemPrompt,
      skills: input.skills,
    }

    const existing = (await this.listAgents()).find(agent => agent.id === input.id)
    let version: string

    if (existing) {
      const updated = await this.updateAgentDraft({ agentId: input.id, ...agentBase })
      version = updated.agent.version
    } else {
      const created = await this.createAgent({ id: input.id, ...agentBase })
      version = created.agent.version
    }

    await this.testAgent(input.id, input.testPrompt)
    await this.publishAgent(input.id)
    return { agentId: input.id, version }
  }

  async publishFromRepo(): Promise<{ skills: PublishedSkill[]; agents: PublishedAgent[] }> {
    await this.ensureWorkspaceTools()

    const shortageSkillRaw = await readFile(join(config.repoRoot, 'skills/shortage-ops/SKILL.md'), 'utf8')
    const schedulingSkillRaw = await readFile(join(config.repoRoot, 'skills/scheduling-ops/SKILL.md'), 'utf8')
    const shortageSystem = await readFile(join(config.repoRoot, 'agents/shortage/SYSTEM.md'), 'utf8')
    const schedulingSystem = await readFile(join(config.repoRoot, 'agents/scheduling/SYSTEM.md'), 'utf8')

    const shortageMeta = parseSkillMd(shortageSkillRaw)
    const schedulingMeta = parseSkillMd(schedulingSkillRaw)

    const shortageSkill = await this.upsertSkill({
      name: config.skillNames.shortage,
      category: shortageMeta.category,
      description: shortageMeta.description,
      instructions: shortageMeta.instructions,
      toolIds: config.tools,
      testPrompt: shortageMeta.testPrompt,
    })

    const schedulingSkill = await this.upsertSkill({
      name: config.skillNames.scheduling,
      category: schedulingMeta.category,
      description: schedulingMeta.description,
      instructions: schedulingMeta.instructions,
      toolIds: config.tools,
      testPrompt: schedulingMeta.testPrompt,
    })

    const shortageSkillRef = `${shortageSkill.skillId}@${shortageSkill.version}`
    const schedulingSkillRef = `${schedulingSkill.skillId}@${schedulingSkill.version}`

    const shortageAgent = await this.upsertAgent({
      id: config.agents.shortage,
      name: '欠料协同智能体',
      description: '欠料协同：催办、语义解析、备料草稿与齐料引用；回复为空时只列待填料号。',
      examplePrompts: ['根据基线包完成催办、语义解析、备料与齐料引用。'],
      systemPrompt: shortageSystem.trim(),
      skills: [shortageSkillRef],
      testPrompt: SHORTAGE_RUN_PROMPT,
    })

    const schedulingAgent = await this.upsertAgent({
      id: config.agents.scheduling,
      name: '排产协同智能体',
      description: '排产三档候选与改期；可解读 writeback-receipt，不谎称已写 MES。',
      examplePrompts: ['根据齐料分析单生成三档排产候选；若有反写回执则一并解读。'],
      systemPrompt: schedulingSystem.trim(),
      skills: [schedulingSkillRef],
      testPrompt: SCHEDULING_RUN_PROMPT,
    })

    return {
      skills: [
        { skillId: shortageSkill.skillId, version: shortageSkill.version },
        { skillId: schedulingSkill.skillId, version: schedulingSkill.version },
      ],
      agents: [
        { agentId: shortageAgent.agentId, version: shortageAgent.version },
        { agentId: schedulingAgent.agentId, version: schedulingAgent.version },
      ],
    }
  }
}
