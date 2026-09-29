import { config } from '../config.js'

export interface LightMesResult<T> {
  success?: boolean
  code?: number
  message?: string
  data?: T
  totalItems?: number
}

const DEFAULT_BASE = 'https://a.lightmes.cn/lightmesapi'

export function mesApiConfigured(): boolean {
  return Boolean(
    config.mesApiBaseUrl?.trim()
    || config.mesApiKey?.trim()
    || config.mesApiToken?.trim()
    || (config.mesAuthHeaderName?.trim() && config.mesAuthHeaderValue?.trim()),
  )
}

export function mesApiBase(): string {
  const raw = config.mesApiBaseUrl?.trim() || DEFAULT_BASE
  return raw.endsWith('/') ? raw.slice(0, -1) : raw
}

export function buildMesAuthHeaders(): Record<string, string> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  }
  const headerName = config.mesAuthHeaderName?.trim()
  const headerValue = config.mesAuthHeaderValue?.trim()
  if (headerName && headerValue) {
    headers[headerName] = headerValue
  }
  const token = config.mesApiToken?.trim()
  if (token) {
    headers.Authorization = token.startsWith('Bearer ') ? token : `Bearer ${token}`
  }
  const apiKey = config.mesApiKey?.trim()
  if (apiKey && !headerName) {
    headers['X-Api-Key'] = apiKey
  }
  return headers
}

export async function lightMesPost<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const url = `${mesApiBase()}${path.startsWith('/') ? path : `/${path}`}`
  const payload = { ...body }
  if (config.mesTid != null && payload.tid == null) {
    payload.tid = config.mesTid
  }
  const res = await fetch(url, {
    method: 'POST',
    headers: buildMesAuthHeaders(),
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(config.t1FetchTimeoutMs),
  })
  const text = await res.text()
  let json: LightMesResult<T> & T
  try {
    json = JSON.parse(text) as LightMesResult<T> & T
  } catch {
    throw new Error(`LightMES ${path} 非 JSON: ${text.slice(0, 200)}`)
  }
  if (!res.ok) {
    throw new Error(`LightMES ${path} HTTP ${res.status}: ${json.message ?? text.slice(0, 200)}`)
  }
  if (json.success === false) {
    throw new Error(`LightMES ${path} 业务失败 code=${json.code}: ${json.message ?? 'unknown'}`)
  }
  if (json.data !== undefined) return json.data as T
  return json as T
}
