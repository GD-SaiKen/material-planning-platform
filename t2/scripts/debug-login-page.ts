import { writeFileSync } from 'node:fs'
import { httpForm } from '../src/http-json.js'

const jar = new Map<string, string>()

async function go(url: string, init: { method?: string; headers?: Record<string, string>; body?: string } = {}, depth = 0): Promise<{ url: string; res: Awaited<ReturnType<typeof httpForm>> }> {
  const cookie = [...jar.entries()].map(([k, v]) => `${k}=${v}`).join('; ')
  const res = await httpForm(url, {
    ...init,
    headers: { ...(init.headers ?? {}), ...(cookie ? { Cookie: cookie } : {}) },
  })
  for (const h of res.setCookies) {
    const part = h.split(';')[0]
    const eq = part.indexOf('=')
    if (eq > 0) jar.set(part.slice(0, eq), part.slice(eq + 1))
  }
  console.log(depth, res.status, url, res.location ?? '')
  if (res.status >= 300 && res.status < 400 && res.location) {
    return go(new URL(res.location, url).toString(), {}, depth + 1)
  }
  return { url, res }
}

const out = await go('http://127.0.0.1:4190/auth/admin/login?return_to=%2Foverview')
writeFileSync('debug-login.html', out.res.body, 'utf8')
console.log('saved', out.url, out.res.status, out.res.body.length)
