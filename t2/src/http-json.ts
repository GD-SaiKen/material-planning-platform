import http from 'node:http'
import https from 'node:https'

export interface HttpJsonResponse<T> {
  status: number
  data: T
  headers: http.IncomingHttpHeaders
  setCookies: string[]
}

export function requestRaw(
  url: string,
  init: {
    method?: string
    headers?: Record<string, string>
    body?: string | Buffer
  } = {},
): Promise<{ status: number; body: string; headers: http.IncomingHttpHeaders; setCookies: string[] }> {
  return new Promise((resolve, reject) => {
    const parsed = new URL(url)
    const transport = parsed.protocol === 'https:' ? https : http
    const req = transport.request(
      parsed,
      {
        method: init.method ?? 'GET',
        headers: init.headers,
      },
      res => {
        const chunks: Buffer[] = []
        res.on('data', chunk => chunks.push(chunk as Buffer))
        res.on('end', () => {
          const setCookies = (res.headers['set-cookie'] ?? []).map(String)
          resolve({
            status: res.statusCode ?? 0,
            body: Buffer.concat(chunks).toString('utf8'),
            headers: res.headers,
            setCookies,
          })
        })
      },
    )
    req.on('error', reject)
    if (init.body) req.write(init.body)
    req.end()
  })
}

export async function httpJson<T>(
  url: string,
  init: {
    method?: string
    headers?: Record<string, string>
    body?: unknown
  } = {},
): Promise<HttpJsonResponse<T>> {
  const method = init.method ?? 'GET'
  const headers = { ...(init.headers ?? {}) }
  let body: string | undefined
  if (init.body !== undefined) {
    body = JSON.stringify(init.body)
    headers['Content-Type'] = 'application/json'
  }
  const res = await requestRaw(url, { method, headers, body })
  let data: T
  try {
    data = JSON.parse(res.body) as T
  } catch {
    throw new Error(`invalid json from ${url}: ${res.body.slice(0, 200)}`)
  }
  return { status: res.status, data, headers: res.headers, setCookies: res.setCookies }
}

export function requestBuffer(
  url: string,
  init: {
    method?: string
    headers?: Record<string, string>
  } = {},
): Promise<{ status: number; body: Buffer; headers: http.IncomingHttpHeaders }> {
  return new Promise((resolve, reject) => {
    const parsed = new URL(url)
    const transport = parsed.protocol === 'https:' ? https : http
    const req = transport.request(
      parsed,
      { method: init.method ?? 'GET', headers: init.headers },
      res => {
        const chunks: Buffer[] = []
        res.on('data', chunk => chunks.push(chunk as Buffer))
        res.on('end', () => {
          resolve({
            status: res.statusCode ?? 0,
            body: Buffer.concat(chunks),
            headers: res.headers,
          })
        })
      },
    )
    req.on('error', reject)
    req.end()
  })
}

export async function httpForm(
  url: string,
  init: {
    method?: string
    headers?: Record<string, string>
    body?: string
  },
): Promise<{ status: number; body: string; headers: http.IncomingHttpHeaders; setCookies: string[]; location?: string }> {
  const res = await requestRaw(url, init)
  const location = res.headers.location ? String(res.headers.location) : undefined
  return { ...res, location }
}
