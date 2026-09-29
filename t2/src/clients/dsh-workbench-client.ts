import { createHash } from 'node:crypto'
import { config } from '../config.js'
import { httpJson, requestRaw } from '../http-json.js'

interface Envelope<T> {
  data: T
}

export interface RunTask {
  id: string
  status: string
  output?: string
  agentVersion?: string
}

function normalizeWorkbenchCookie(raw?: string): string | undefined {
  const value = raw?.trim()
  if (!value) return undefined
  if (value.includes('=')) return value
  return `dsh_work_session=${value}`
}

export class DshWorkbenchClient {
  private readonly baseUrl: string
  private readonly cookie?: string
  private readonly origin: string
  private readonly mock: boolean

  constructor(baseUrl: string, cookie?: string, mock = false, origin?: string) {
    this.baseUrl = baseUrl
    this.cookie = normalizeWorkbenchCookie(cookie)
    this.mock = mock
    this.origin = origin ?? config.dshWorkbenchOrigin
  }

  private portalHost(): string {
    try {
      return new URL(this.origin).host
    } catch {
      return 'localhost:4174'
    }
  }

  private headers(method: string, extra?: Record<string, string>): Record<string, string> {
    const h: Record<string, string> = { Host: this.portalHost(), ...(extra ?? {}) }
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
        headers: this.headers(method, body !== undefined ? { 'Content-Type': 'application/json' } : undefined),
        body,
      },
    )
    if (res.status < 200 || res.status >= 300) {
      const msg = (res.data as { error?: { message?: string } }).error?.message
        ?? JSON.stringify(res.data).slice(0, 200)
      throw new Error(`dsh workbench ${path} failed ${res.status}: ${msg}`)
    }
    return (res.data as Envelope<T>).data
  }

  async health(): Promise<boolean> {
    if (this.mock) return true
    try {
      await this.request('GET', '/api/workbench/v1/session')
      return true
    } catch {
      return false
    }
  }

  async createSession(agentId: string, title: string): Promise<{ id: string }> {
    if (this.mock) return { id: `mock-session-${agentId}` }
    return this.request('POST', '/api/workbench/v1/sessions', { agentId, title })
  }

  async uploadSessionFile(sessionId: string, fileName: string, content: string): Promise<{ id: string }> {
    if (this.mock) {
      return { id: `mock-file-${createHash('sha256').update(fileName).digest('hex').slice(0, 8)}` }
    }
    const bytes = Buffer.from(content, 'utf8')
    const res = await requestRaw(`${this.baseUrl}/api/workbench/v1/sessions/${sessionId}/files`, {
      method: 'POST',
      headers: this.headers('POST', {
        'Content-Type': 'application/octet-stream',
        'X-File-Name': encodeURIComponent(fileName),
        'Content-Length': String(bytes.length),
      }),
      body: bytes,
    })
    let parsed: Envelope<{ id: string }> | { error?: { message?: string } }
    try {
      parsed = JSON.parse(res.body) as Envelope<{ id: string }>
    } catch {
      throw new Error(`dsh workbench upload invalid json: ${res.body.slice(0, 200)}`)
    }
    if (res.status < 200 || res.status >= 300) {
      const msg = (parsed as { error?: { message?: string } }).error?.message ?? res.body.slice(0, 200)
      throw new Error(`upload failed ${res.status}: ${msg}`)
    }
    return (parsed as Envelope<{ id: string }>).data
  }

  async startRun(sessionId: string, prompt: string, fileIds: string[], idempotencyKey: string): Promise<RunTask> {
    if (this.mock) {
      const output = this.mockOutput(prompt, fileIds)
      return { id: `mock-run-${idempotencyKey.slice(0, 12)}`, status: 'succeeded', output }
    }
    return this.request('POST', `/api/workbench/v1/sessions/${sessionId}/runs`, {
      prompt,
      fileIds,
      idempotencyKey,
    })
  }

  async waitForRun(runId: string, timeoutMs = 30 * 60 * 1000): Promise<RunTask> {
    if (this.mock) {
      const task = await this.getRun(runId)
      return { ...task, status: 'succeeded', output: task.output ?? this.mockOutput('mock', []) }
    }

    const deadline = Date.now() + timeoutMs
    let assistant = ''
    let status = 'running'
    let agentVersion = ''

    while (Date.now() < deadline) {
      const events = await this.readSse(runId)
      for (const evt of events) {
        if (evt.type === 'assistant.delta' && evt.data) assistant += evt.data
        if (evt.type === 'assistant.completed' && evt.data) assistant = evt.data
        if (evt.type === 'run.failed') status = 'failed'
        if (evt.type === 'run.completed') status = 'succeeded'
        if (evt.agentVersion) agentVersion = evt.agentVersion
      }
      const task = await this.getRun(runId)
      status = task.status
      if (task.output) assistant = task.output
      if (task.agentVersion) agentVersion = task.agentVersion
      if (status === 'succeeded' || status === 'failed' || status === 'cancelled') {
        return { id: runId, status, output: assistant, agentVersion }
      }
      await sleep(1000)
    }
    throw new Error(`run ${runId} timeout after ${timeoutMs}ms`)
  }

  async getRun(runId: string): Promise<RunTask> {
    if (this.mock) {
      return { id: runId, status: 'succeeded', output: this.mockOutput('mock', []), agentVersion: 'mock@0.1.0' }
    }
    return this.request('GET', `/api/workbench/v1/runs/${runId}`)
  }

  private async readSse(runId: string): Promise<Array<{ type: string; data?: string; agentVersion?: string }>> {
    const res = await requestRaw(`${this.baseUrl}/api/workbench/v1/runs/${runId}/events`, {
      method: 'GET',
      headers: this.headers('GET'),
    })
    if (res.status < 200 || res.status >= 300) return []
    const events: Array<{ type: string; data?: string; agentVersion?: string }> = []
    for (const block of res.body.split('\n\n')) {
      const lines = block.split('\n')
      let eventType = ''
      let data = ''
      for (const line of lines) {
        if (line.startsWith('event:')) eventType = line.slice(6).trim()
        if (line.startsWith('data:')) data += line.slice(5).trim()
      }
      if (!eventType) continue
      let payload: Record<string, unknown> = {}
      try {
        payload = JSON.parse(data) as Record<string, unknown>
      } catch {
        payload = { displayMessage: data }
      }
      const display = (payload.displayMessage ?? payload.display_message ?? payload.message ?? '') as string
      events.push({
        type: eventType,
        data: display || (typeof payload.output === 'string' ? payload.output : undefined),
        agentVersion: payload.agentVersion as string | undefined,
      })
    }
    return events
  }

  private mockOutput(prompt: string, _fileIds: string[]): string {
    if (prompt.includes('排产') || prompt.includes('齐料')) {
      return `## 三档候选
### 方案 A（保守）
- 维持当前可排工单，最少改期

### 方案 B（平衡）
- 优先 9/5 前可排工单，负荷折中

### 方案 C（激进）
- 优先交期，部分工单跨周调整

## 改期影响
- WO-2026-0901-A 由 9/3 调至 9/8

## 签字提示
- [ ] 跨周/跨线项：WO-2026-0901-A 需人工签字
`
    }
    return `## 催办话术草稿
- [高] 料号 PN-88421 话术：请确认交期，影响 9/5 排产
- [中] 料号 PN-77210 话术：回复日期格式异常，请补 YYYY-MM-DD

## 语义解析
| 料号 | 原文 | 映射交期 | 置信 |
|------|------|----------|------|
| PN-88421 | 周三到 | 2026-09-03 | 中 |
| PN-77210 | 尽快 | 待人工确认 | 低 |

## 缺口归因
- 工单 WO-2026-0901-A 缺 PN-88421 压住 A 线
`
  }

  async runAgent(input: {
    agentId: string
    title: string
    fileName: string
    fileContent: string
    prompt: string
    idempotencyKey: string
    extraFiles?: Array<{ fileName: string; fileContent: string }>
  }): Promise<{ runId: string; output: string; agentVersion?: string; status: string }> {
    const runOnce = async (key: string) => {
      const session = await this.createSession(input.agentId, input.title)
      const file = await this.uploadSessionFile(session.id, input.fileName, input.fileContent)
      const extraIds: string[] = []
      for (const extra of input.extraFiles ?? []) {
        const uploaded = await this.uploadSessionFile(session.id, extra.fileName, extra.fileContent)
        extraIds.push(uploaded.id)
      }
      const started = await this.startRun(session.id, input.prompt, [file.id, ...extraIds], key)
      if (this.mock) {
        return {
          runId: started.id,
          output: started.output ?? this.mockOutput(input.prompt, [file.id]),
          agentVersion: started.agentVersion,
          status: 'succeeded' as const,
        }
      }
      const finished = await this.waitForRun(started.id)
      return {
        runId: finished.id,
        output: finished.output ?? '',
        agentVersion: finished.agentVersion,
        status: finished.status,
      }
    }
    try {
      return await runOnce(input.idempotencyKey)
    } catch (err) {
      if (this.mock) throw err
      return await runOnce(`${input.idempotencyKey}-retry`)
    }
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise(resolve => setTimeout(resolve, ms))
}
