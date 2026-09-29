/** 工作台 / pipeline 与 Skill 对齐的 Run 提示词。 */

import { config } from './config.js'

export const SHORTAGE_RUN_PROMPT_FULL =
  '根据已挂载的 baseline-package.md：先 read 一次该文件（不要用 glob/grep 扫目录）。'
  + '覆盖「齐套摘要」与「欠料台账」全量：催办话术、语义解析、备料草稿、齐料引用（抄齐套摘要五数，不重算）；'
  + '台账「回复」为空的行只列入「待采购填写」，禁止编造交期；'
  + '若含「分片索引」可按需 read short-*.md。仅使用 read，直接输出 Markdown。'

export const SHORTAGE_RUN_PROMPT_SLICE =
  '根据已挂载的 baseline-package.md：先 read 一次该文件（不要用 glob/grep 扫目录）。'
  + '仅针对「齐套摘要」+ 欠料台账前 5 条：催办、语义解析、备料草稿、齐料引用；'
  + '回复为空的只列待填，不编造交期。直接输出 Markdown，不要调用其他工具。'

export const SCHEDULING_RUN_PROMPT_FULL =
  '根据已挂载的 kit-analysis.md：先 read 一次该文件（不要用 glob/grep）。'
  + '结合齐套摘要与齐套矩阵全量，输出三档排产候选（保守/平衡/激进）与改期影响；'
  + '若用户另附 writeback-receipt.md 且要求解读反写，可 read 该文件并解读 writeStatus，不得谎称已写 MES；'
  + '无回执则写「反写待 T1」。若含分片索引可按需 read kit-*.md。仅 read，禁止 glob/grep/bash。'

export const SCHEDULING_RUN_PROMPT_SLICE =
  '根据已挂载的 kit-analysis.md：先 read 一次该文件（不要用 glob/grep）。'
  + '仅结合齐套摘要与前 3 条工单，输出三档排产候选与改期影响；'
  + '无 writeback-receipt.md 时写反写待 T1。直接输出 Markdown，不要调用其他工具。'

export const SHORTAGE_RUN_PROMPT = config.fullAgentRun ? SHORTAGE_RUN_PROMPT_FULL : SHORTAGE_RUN_PROMPT_SLICE
export const SCHEDULING_RUN_PROMPT = config.fullAgentRun ? SCHEDULING_RUN_PROMPT_FULL : SCHEDULING_RUN_PROMPT_SLICE

const SHORTAGE_SECTION = /## 欠料台账[^\n]*\n([\s\S]*?)(?=\n## |\n*$)/
const KIT_SECTION = /## 齐套矩阵[^\n]*\n([\s\S]*?)(?=\n## |\n*$)/

function takeBulletLines(sectionBody: string, maxLines: number): string {
  const lines = sectionBody.split('\n').filter(line => line.startsWith('- '))
  if (lines.length <= maxLines) return sectionBody.trimEnd()
  return `${lines.slice(0, maxLines).join('\n')}\n- …（其余行见完整基线包，本轮不必展开）`
}

/** demo 竖切时缩小上传体积；生产全量时原样返回。 */
export function narrowBaselineMarkdown(full: string, options?: { maxShortRows?: number; maxKitRows?: number }): string {
  if (config.fullAgentRun) return full.trimEnd()

  const maxShort = options?.maxShortRows ?? 5
  const maxKit = options?.maxKitRows ?? 3
  let out = full

  const shortMatch = full.match(SHORTAGE_SECTION)
  if (shortMatch) {
    const narrowed = takeBulletLines(shortMatch[1], maxShort)
    out = out.replace(shortMatch[1], `\n${narrowed}\n`)
  }

  const kitMatch = out.match(KIT_SECTION)
  if (kitMatch) {
    const narrowed = takeBulletLines(kitMatch[1], maxKit)
    out = out.replace(kitMatch[1], `\n${narrowed}\n`)
  }

  return `${out.trimEnd()}\n\n> 本轮为竖切验收：仅处理上文列出的欠料/工单子集。\n`
}

export function agentFileContent(markdown: string, _stage: 'shortage' | 'scheduling'): string {
  if (config.fullAgentRun) return markdown.trimEnd()
  return narrowBaselineMarkdown(markdown, { maxShortRows: 5, maxKitRows: 3 })
}
