import { copyFile, mkdir, readdir, stat } from 'node:fs/promises'
import { basename, join } from 'node:path'
import { config } from '../config.js'

export async function ensureInboxDir(): Promise<string> {
  const dir = config.kaoheInboxDir
  await mkdir(dir, { recursive: true })
  return dir
}

export async function copyIntoInbox(sourcePath: string, destFileName: string): Promise<string> {
  const inbox = await ensureInboxDir()
  const dest = join(inbox, destFileName)
  await copyFile(sourcePath, dest)
  return dest
}

export async function latestMatchingFile(dir: string, pattern: RegExp): Promise<string | null> {
  let entries: string[]
  try {
    entries = await readdir(dir)
  } catch {
    return null
  }
  let best: { path: string; mtime: number } | null = null
  for (const name of entries) {
    if (!pattern.test(name)) continue
    const path = join(dir, name)
    try {
      const info = await stat(path)
      if (!info.isFile()) continue
      if (!best || info.mtimeMs > best.mtime) best = { path, mtime: info.mtimeMs }
    } catch {
      continue
    }
  }
  return best?.path ?? null
}

export function qlbgDestName(sourcePath: string): string {
  const base = basename(sourcePath)
  return base.toLowerCase().endsWith('.xlsx') ? base : `QLBG按人员RENA-${Date.now()}.xlsx`
}

export function tuyinDestName(sourcePath: string): string {
  const base = basename(sourcePath)
  return base.toLowerCase().endsWith('.xlsx') ? base : `齐套涂印V2-${Date.now()}.xlsx`
}

export function mesDestName(): string {
  return `MES-auto-${new Date().toISOString().slice(0, 10)}.xlsx`
}
