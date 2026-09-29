#!/usr/bin/env node
import { httpForm, httpJson, requestRaw } from '../src/http-json.js'

const AUTH_BASE = 'http://auth.localhost:8088'
// OIDC redirect_uri is registered as localhost; login must use the same host or oidc_tx cookie won't match callback.
const DSH_BASE = 'http://localhost:4190'
const DSH_PORTAL_HOST = 'localhost:4174'
const WORKBENCH_LOGIN = `${DSH_BASE}/auth/workbench/login?return_to=%2F`

function withDshPortalHeaders(headers: Record<string, string> = {}): Record<string, string> {
  return { Host: DSH_PORTAL_HOST, ...headers }
}
const USER = process.env.DSH_WORKBENCH_USER ?? process.env.DSH_ADMIN_USER ?? 'ai-hub-platform-admin'
const PASS = process.env.DSH_WORKBENCH_PASSWORD ?? process.env.DSH_ADMIN_PASSWORD ?? 'local-only-uat-user-password'

class CookieJar {
  private readonly map = new Map<string, string>()

  ingest(setCookies: string[]) {
    for (const header of setCookies) {
      const part = header.split(';')[0]
      const eq = part.indexOf('=')
      if (eq < 1) continue
      this.map.set(part.slice(0, eq).trim(), part.slice(eq + 1).trim())
    }
  }

  header() {
    return [...this.map.entries()].map(([k, v]) => `${k}=${v}`).join('; ')
  }

  get(name: string) {
    return this.map.get(name)
  }
}

function normalizeDshUrl(url: string): string {
  return new URL(url, DSH_BASE).toString()
}

async function follow(
  url: string,
  jar: CookieJar,
  init: { method?: string; headers?: Record<string, string>; body?: string } = {},
  max = 15,
) {
  let current = normalizeDshUrl(url)
  let method = init.method ?? 'GET'
  let body = init.body
  let headers = { ...(init.headers ?? {}) }
  for (let i = 0; i < max; i++) {
    const cookie = jar.header()
    const res = await requestRaw(current, {
      method,
      headers: withDshPortalHeaders(cookie ? { ...headers, Cookie: cookie } : headers),
      body,
    })
    jar.ingest(res.setCookies)
    if (res.status >= 300 && res.status < 400 && res.headers.location) {
      current = normalizeDshUrl(new URL(String(res.headers.location), current).toString())
      method = 'GET'
      body = undefined
      headers = {}
      continue
    }
    return { res, url: current }
  }
  throw new Error('too many redirects')
}

async function postJsonFollow<T>(
  url: string,
  jar: CookieJar,
  body: Record<string, unknown>,
  referer: string,
): Promise<T> {
  let current = url
  let method = 'POST'
  const payload = JSON.stringify(body)
  for (let i = 0; i < 15; i++) {
    const cookie = jar.header()
    const res = await requestRaw(current, {
      method,
      headers: {
        ...(cookie ? { Cookie: cookie } : {}),
        'Content-Type': 'application/json',
        Accept: 'application/json',
        Origin: AUTH_BASE,
        Referer: referer,
      },
      body: method === 'POST' ? payload : undefined,
    })
    jar.ingest(res.setCookies)
    if (res.status >= 300 && res.status < 400 && res.headers.location) {
      current = new URL(String(res.headers.location), current).toString()
      method = 'GET'
      continue
    }
    if (!res.body.trim()) {
      throw new Error(`empty response from ${current} (status ${res.status})`)
    }
    try {
      return JSON.parse(res.body) as T
    } catch {
      throw new Error(`invalid json from ${current}: ${res.body.slice(0, 200)}`)
    }
  }
  throw new Error('too many redirects on flow executor POST')
}

async function main() {
  const dshJar = new CookieJar()
  const authJar = new CookieJar()

  const loginStart = await httpForm(WORKBENCH_LOGIN, {
    headers: withDshPortalHeaders(dshJar.header() ? { Cookie: dshJar.header() } : {}),
  })
  dshJar.ingest(loginStart.setCookies)
  const authorizeUrl = loginStart.location
  if (!authorizeUrl || loginStart.status < 300 || loginStart.status >= 400) {
    throw new Error(`missing authorize redirect from workbench login (${loginStart.status})`)
  }

  const authorize = await httpForm(authorizeUrl, {
    headers: authJar.header() ? { Cookie: authJar.header() } : undefined,
  })
  authJar.ingest(authorize.setCookies)
  const flowLocation = authorize.location
  if (!flowLocation?.includes('/if/flow/default-authentication-flow/')) {
    throw new Error(`unexpected authentik flow redirect: ${flowLocation ?? 'none'}`)
  }

  const flowUrl = flowLocation.startsWith('http') ? flowLocation : `${AUTH_BASE}${flowLocation}`
  const flowPath = flowLocation.startsWith('http')
    ? new URL(flowLocation).pathname + new URL(flowLocation).search
    : flowLocation

  await follow(flowUrl, authJar)

  const flowQuery = flowPath.includes('?') ? flowPath.split('?')[1] : ''
  const encodedQuery = encodeURIComponent(flowQuery)
  const executorUrl = `${AUTH_BASE}/api/v3/flows/executor/default-authentication-flow/?query=${encodedQuery}`

  const initial = await httpJson<{ component: string }>(executorUrl, {
    headers: authJar.header() ? { Cookie: authJar.header() } : undefined,
  })
  authJar.ingest(initial.setCookies)
  if (initial.data.component !== 'ak-stage-identification') {
    throw new Error(`unexpected flow stage: ${initial.data.component}`)
  }

  const identified = await postJsonFollow<{ component: string; to?: string }>(
    executorUrl,
    authJar,
    {
      component: 'ak-stage-identification',
      uid_field: USER,
      password: PASS,
    },
    `${AUTH_BASE}${flowPath}`,
  )
  if (identified.component !== 'xak-flow-redirect' || !identified.to) {
    throw new Error(`identification failed: ${JSON.stringify(identified).slice(0, 200)}`)
  }

  const oauth = await httpForm(`${AUTH_BASE}${identified.to}`, {
    headers: authJar.header() ? { Cookie: authJar.header() } : undefined,
  })
  authJar.ingest(oauth.setCookies)
  const callbackUrl = oauth.location
  if (!callbackUrl?.includes('/auth/workbench/callback')) {
    throw new Error(`missing workbench callback redirect: ${callbackUrl ?? 'none'}`)
  }

  await follow(callbackUrl, dshJar, {
    headers: dshJar.header() ? { Cookie: dshJar.header() } : undefined,
  })

  const session = dshJar.get('dsh_work_session')
  if (!session) throw new Error('dsh_work_session cookie not set after login')
  process.stdout.write(session)
}

main().catch(err => {
  console.error(err)
  process.exit(1)
})
