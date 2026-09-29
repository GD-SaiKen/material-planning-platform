import { config } from '../config.js'
import { httpJson, requestBuffer, requestRaw } from '../http-json.js'

interface Envelope<T> {
  data: T
}

function normalizeCookie(raw?: string): string | undefined {
  const value = raw?.trim()
  if (!value) return undefined
  if (value.includes('=')) return value
  return `dsh_work_session=${value}`
}

export interface WorkspaceFileSummary {
  id: string
  name: string
  logicalFileId: string
  versionNo: number
}

export interface WorkspaceFileVersion {
  versionNo: number
  fileId: string
  current: boolean
}

export class DshWorkspaceClient {
  private readonly baseUrl: string
  private readonly cookie?: string
  private readonly origin: string

  constructor(baseUrl = config.dshWorkBaseUrl, cookie?: string, origin?: string) {
    this.baseUrl = baseUrl
    this.cookie = normalizeCookie(cookie ?? process.env.DSH_WORKBENCH_COOKIE)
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
    if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) h.Origin = this.origin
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
      throw new Error(`workspace ${path} failed ${res.status}: ${msg}`)
    }
    return (res.data as Envelope<T>).data
  }

  async uploadNewFile(workspaceId: string, fileName: string, bytes: Buffer, mimeType: string): Promise<{
    logicalFileId: string | null
    versionNo: number | null
    id: string
  }> {
    const res = await requestRaw(`${this.baseUrl}/api/workbench/v1/workspaces/${workspaceId}/files`, {
      method: 'POST',
      headers: this.headers('POST', {
        'Content-Type': mimeType,
        'X-File-Name': encodeURIComponent(fileName),
        'Content-Length': String(bytes.length),
      }),
      body: bytes,
    })
    const parsed = JSON.parse(res.body) as Envelope<{
      id: string
      logicalFileId: string | null
      versionNo: number | null
    }>
    if (res.status < 200 || res.status >= 300) {
      throw new Error(`upload failed ${res.status}: ${res.body.slice(0, 200)}`)
    }
    return parsed.data
  }

  async uploadNewVersion(
    workspaceId: string,
    logicalFileId: string,
    fileName: string,
    bytes: Buffer,
    mimeType: string,
    note?: string,
  ): Promise<{ versionNo: number }> {
    const headers: Record<string, string> = {
      'Content-Type': mimeType,
      'X-File-Name': encodeURIComponent(fileName),
      'Content-Length': String(bytes.length),
    }
    if (note) headers['X-File-Note'] = encodeURIComponent(note)
    const res = await requestRaw(
      `${this.baseUrl}/api/workbench/v1/workspaces/${workspaceId}/files/${logicalFileId}/versions`,
      { method: 'POST', headers: this.headers('POST', headers), body: bytes },
    )
    const parsed = JSON.parse(res.body) as Envelope<{ versionNo: number }>
    if (res.status < 200 || res.status >= 300) {
      throw new Error(`upload version failed ${res.status}: ${res.body.slice(0, 200)}`)
    }
    return parsed.data
  }

  async listFiles(workspaceId: string, query = ''): Promise<WorkspaceFileSummary[]> {
    const q = query ? `?query=${encodeURIComponent(query)}` : ''
    const page = await this.request<{ items: Array<{
      id: string
      name: string
      logicalFileId: string
      versionNo: number
    }> }>('GET', `/api/workbench/v1/workspaces/${workspaceId}/files${q}`)
    return page.items.map(i => ({
      id: i.id,
      name: i.name,
      logicalFileId: i.logicalFileId,
      versionNo: i.versionNo,
    }))
  }

  async listVersions(workspaceId: string, logicalFileId: string): Promise<WorkspaceFileVersion[]> {
    const page = await this.request<{
      items: Array<{ versionNo: number; fileId: string; current: boolean }>
    }>('GET', `/api/workbench/v1/workspaces/${workspaceId}/files/${logicalFileId}/versions`)
    return page.items
  }

  async downloadVersion(
    workspaceId: string,
    logicalFileId: string,
    versionNo: number,
  ): Promise<Buffer> {
    const res = await requestBuffer(
      `${this.baseUrl}/api/workbench/v1/workspaces/${workspaceId}/files/${logicalFileId}/versions/${versionNo}/download`,
      { method: 'GET', headers: this.headers('GET') },
    )
    if (res.status < 200 || res.status >= 300) {
      throw new Error(`download failed ${res.status}`)
    }
    return res.body
  }

  async getCurrentVersionNo(workspaceId: string, logicalFileId: string): Promise<number> {
    const versions = await this.listVersions(workspaceId, logicalFileId)
    const current = versions.find(v => v.current) ?? versions[0]
    if (!current) throw new Error('no file versions')
    return current.versionNo
  }
}
