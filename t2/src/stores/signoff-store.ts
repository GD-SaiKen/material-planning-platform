import type { CorrectionLog, DraftRecord, SignoffRecord } from '../types.js'
import { loadJson, saveJson, storePath } from './json-store.js'

export class SignOffStore {
  constructor(private readonly dataDir: string) {}

  async listDrafts(): Promise<DraftRecord[]> {
    return loadJson<DraftRecord[]>(storePath(this.dataDir, 'drafts.json'), [])
  }

  async saveDraft(draft: DraftRecord): Promise<void> {
    const list = await this.listDrafts()
    list.push(draft)
    await saveJson(storePath(this.dataDir, 'drafts.json'), list)
  }

  async adoptDraft(id: string, operator = 'mc-demo'): Promise<DraftRecord | undefined> {
    const list = await this.listDrafts()
    const d = list.find(x => x.id === id)
    if (!d) return undefined
    d.status = 'adopted'
    d.humanOutput = d.aiOutput
    await saveJson(storePath(this.dataDir, 'drafts.json'), list)
    return d
  }

  async rejectDraft(id: string): Promise<DraftRecord | undefined> {
    const list = await this.listDrafts()
    const d = list.find(x => x.id === id)
    if (!d) return undefined
    d.status = 'rejected'
    await saveJson(storePath(this.dataDir, 'drafts.json'), list)
    return d
  }

  async adoptAllPending(): Promise<DraftRecord[]> {
    const list = await this.listDrafts()
    for (const d of list) {
      if (d.status === 'pending') {
        d.status = 'adopted'
        d.humanOutput = d.aiOutput
      }
    }
    await saveJson(storePath(this.dataDir, 'drafts.json'), list)
    return list
  }

  async rejectAllPending(): Promise<DraftRecord[]> {
    const list = await this.listDrafts()
    for (const d of list) {
      if (d.status === 'pending') d.status = 'rejected'
    }
    await saveJson(storePath(this.dataDir, 'drafts.json'), list)
    return list
  }

  async editDraft(id: string, humanOutput: string, operator = 'mc-demo'): Promise<{ draft: DraftRecord; correction: CorrectionLog } | undefined> {
    const list = await this.listDrafts()
    const d = list.find(x => x.id === id)
    if (!d) return undefined
    const correction: CorrectionLog = {
      id: `corr-${Date.now()}`,
      draftId: id,
      field: 'body',
      aiValue: d.aiOutput.slice(0, 500),
      humanValue: humanOutput.slice(0, 500),
      operator,
      at: new Date().toISOString(),
    }
    d.status = 'edited'
    d.humanOutput = humanOutput
    const corrections = await this.listCorrections()
    corrections.push(correction)
    await saveJson(storePath(this.dataDir, 'drafts.json'), list)
    await saveJson(storePath(this.dataDir, 'corrections.json'), corrections)
    return { draft: d, correction }
  }

  async listCorrections(): Promise<CorrectionLog[]> {
    return loadJson<CorrectionLog[]>(storePath(this.dataDir, 'corrections.json'), [])
  }

  async listSignoffs(): Promise<SignoffRecord[]> {
    return loadJson<SignoffRecord[]>(storePath(this.dataDir, 'signoffs.json'), [])
  }

  async requireSignoff(record: SignoffRecord): Promise<void> {
    const list = await this.listSignoffs()
    list.push(record)
    await saveJson(storePath(this.dataDir, 'signoffs.json'), list)
  }

  async sign(id: string, signedBy: string): Promise<SignoffRecord | undefined> {
    const list = await this.listSignoffs()
    const s = list.find(x => x.id === id)
    if (!s) return undefined
    s.signedBy = signedBy
    s.signedAt = new Date().toISOString()
    await saveJson(storePath(this.dataDir, 'signoffs.json'), list)
    return s
  }

  async resetRound(): Promise<void> {
    await saveJson(storePath(this.dataDir, 'drafts.json'), [])
    await saveJson(storePath(this.dataDir, 'signoffs.json'), [])
    await saveJson(storePath(this.dataDir, 'corrections.json'), [])
  }
}
