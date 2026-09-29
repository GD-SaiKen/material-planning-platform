import type { GateColor, RedLightTicket } from '../types.js'
import { loadJson, saveJson, storePath } from './json-store.js'

export class GateStore {
  constructor(private readonly dataDir: string) {}

  async getGate(): Promise<GateColor> {
    const state = await loadJson<{ gate: GateColor }>(storePath(this.dataDir, 'gate.json'), { gate: 'green' })
    return state.gate
  }

  async setGate(gate: GateColor, reason?: string): Promise<void> {
    await saveJson(storePath(this.dataDir, 'gate.json'), {
      gate,
      reason,
      updatedAt: new Date().toISOString(),
    })
  }

  async listRedTickets(): Promise<RedLightTicket[]> {
    return loadJson<RedLightTicket[]>(storePath(this.dataDir, 'red-tickets.json'), [])
  }

  async openRedTicket(ticket: RedLightTicket): Promise<void> {
    const list = await this.listRedTickets()
    list.push(ticket)
    await saveJson(storePath(this.dataDir, 'red-tickets.json'), list)
    await this.setGate('red', ticket.reason)
  }

  async resolveRedTicket(id: string): Promise<void> {
    const list = await this.listRedTickets()
    const item = list.find(t => t.id === id)
    if (item) item.resolvedAt = new Date().toISOString()
    await saveJson(storePath(this.dataDir, 'red-tickets.json'), list)
    const open = list.filter(t => !t.resolvedAt)
    if (open.length === 0) await this.setGate('green')
  }

  async reset(): Promise<void> {
    await this.setGate('green')
    await saveJson(storePath(this.dataDir, 'red-tickets.json'), [])
  }
}
